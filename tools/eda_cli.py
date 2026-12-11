"""嘉立创 EDA 专业版官方 CLI。所有设计调用均绑定会话与工程。"""
import argparse
import atexit
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from project import load_project


class CliError(RuntimeError):
    """保留 CLI 错误正文；invoke 超时或连接中断后的写入结果需要回读。"""

    def __init__(self, message, detail=None):
        super().__init__(message)
        self.detail = detail


def executable():
    explicit = os.environ.get('EDA_CLI')
    if explicit:
        if not Path(explicit).is_absolute() or not Path(explicit).is_file():
            raise CliError('EDA_CLI 必须指向客户端可执行文件的绝对路径')
        return explicit
    path = shutil.which('lceda-pro') or shutil.which('easyeda-pro')
    if not path:
        raise CliError('找不到官方 CLI：安装专业版桌面客户端并将其加入 PATH，或设置 EDA_CLI')
    return path


def _run(arguments, timeout):
    try:
        process = subprocess.run([executable(), *arguments], capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise CliError('CLI 等待超时。操作可能仍在执行，请独立回读；未自动重试') from exc
    except OSError as exc:
        raise CliError('无法运行 CLI：%s' % exc) from exc
    try:
        stdout = process.stdout.decode('utf-8-sig').strip()
    except UnicodeDecodeError as exc:
        raise CliError('CLI stdout 不是有效的 UTF-8，无法验证返回数据') from exc
    stderr = process.stderr.decode('utf-8-sig', errors='replace').strip()
    try:
        reply = json.loads(stdout)
    except ValueError as exc:
        raise CliError('CLI 返回非 JSON：' + (stderr or stdout)[:500],
                       {'stdout': stdout, 'stderr': stderr}) from exc
    if process.returncode or not isinstance(reply, dict) or reply.get('ok') is not True:
        error = reply.get('error', reply) if isinstance(reply, dict) else reply
        raise CliError('CLI 调用失败：' + json.dumps(error, ensure_ascii=False)[:1000], reply)
    return reply.get('value')


def doctor():
    value = _run(['doctor'], timeout=15)
    if not isinstance(value, dict) or any(value.get(k) is not True for k in
                                           ('connected', 'versionMatch', 'resultChannel')):
        raise CliError('CLI 未通过连接、版本匹配或结果通道检查', value)
    return value


def sessions():
    result = _run(['session', 'list'], timeout=15)
    if not isinstance(result, list) or any(not isinstance(item, dict) or not item.get('sessionId')
                                           for item in result):
        raise CliError('CLI 会话清单格式异常', result)
    return result


def _invoke(session_id, code, timeout):
    milliseconds = int(timeout * 1000)
    if not 1 <= milliseconds <= 86400000:
        raise ValueError('CLI timeout must be between 0.001 and 86400 seconds')
    # File transport also keeps long generated JavaScript below the Windows argv limit.
    with tempfile.TemporaryDirectory(prefix='eda-cli-') as folder:
        source = Path(folder) / 'invoke.js'
        source.write_bytes(code.encode('utf-8'))
        return _run(['invoke', '--session', str(session_id), '--timeout', str(milliseconds),
                     '--code-file', str(source)], timeout + 10)


class Session:
    def __init__(self, project_uuid, session_id):
        if not isinstance(project_uuid, str) or not project_uuid.strip() or not session_id:
            raise CliError('调用需要 project_uuid 和 session ID')
        self.project_uuid = project_uuid
        self.session_id = str(session_id)

    @classmethod
    def connect(cls, project_uuid, session_id=None):
        if not isinstance(project_uuid, str) or not project_uuid.strip():
            raise CliError('请在 project.json 填写 project_uuid')
        explicit = session_id or os.environ.get('EDA_SESSION')
        if explicit:
            session = cls(project_uuid, explicit)
            session.invoke('return true;', timeout=15)
            return session
        matches = []
        for item in sessions():
            if item.get('status') != 'alive':
                continue
            sid = item['sessionId']
            try:
                actual = _invoke(sid, 'return (await eda.dmt_Project.getCurrentProjectInfo())?.uuid || null;', 15)
            except CliError as exc:
                detail = exc.detail if isinstance(exc.detail, dict) else {}
                error = detail.get('error')
                # A start-page renderer may have no command space. A disappearing session
                # cannot be selected. Other errors leave its identity unknown: fail closed.
                if isinstance(error, dict) and error.get('code') in ('COMMAND_SPACE_NOT_READY', 'SESSION_NOT_FOUND'):
                    continue
                raise CliError('无法核对窗口 %s，请用 EDA_SESSION 指定目标窗口：%s' % (sid, exc), exc.detail) from exc
            if actual == project_uuid:
                matches.append(sid)
        if len(matches) != 1:
            raise CliError('匹配工程的会话数为 %d；请核实工程并用 EDA_SESSION 指定目标窗口' % len(matches))
        return cls(project_uuid, matches[0])

    @staticmethod
    def doctor():
        return doctor()

    def invoke(self, code, timeout=120):
        # Scope assertion and payload run in the same session invocation, including cached bindings.
        guard = "if ((await eda.dmt_Project.getCurrentProjectInfo())?.uuid !== %s) throw Error('project scope drift');\n"
        return _invoke(self.session_id, guard % json.dumps(self.project_uuid) + code, timeout)


@lru_cache(maxsize=16)
def _binding(project_uuid, session_id, binary):
    return Session.connect(project_uuid, session_id)


def project_session(cfg=None):
    if cfg is None:
        cfg = load_project()
    return _binding(cfg.get('project_uuid'), os.environ.get('EDA_SESSION'), os.environ.get('EDA_CLI'))


def ex(code, timeout=120):
    """项目脚本共用入口。业务返回值原样交给调用方检查，传输失败直接停止。"""
    return project_session().invoke(code, timeout)


# Shared source fragments for scripts that explicitly open a target schematic.
# The quoted page placeholder is supplied by the caller, sometimes in a larger JS template.
def open_page_js(page_expression):
    return """
    const intendedPage = %s;
    const openedTab = await eda.dmt_EditorControl.openDocument(intendedPage);
    if (!openedTab || !await eda.dmt_EditorControl.waitForDocumentReady(openedTab))
        throw Error('schematic page not ready');
    const activePage = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    if (activePage?.uuid !== intendedPage || activePage.documentType !== 1)
        throw Error('schematic page scope drift');
    """ % page_expression


def page_guard(page_uuid):
    return ("if ((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid !== %s) "
            "throw Error('schematic page scope drift');\n") % json.dumps(page_uuid)


def save_page(page_uuid):
    result = ex(page_guard(page_uuid) + 'return await eda.sch_Document.save();')
    if result is not True:
        raise CliError('原理图保存失败，请回读目标图页')
    return True


_JS_DOC = ("const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();"
           "return d?{uuid:d.uuid,tabId:d.tabId,documentType:d.documentType}:null;")


def remember_doc(quiet=False):
    session = project_session()
    doc = session.invoke(_JS_DOC)
    if not doc:
        return None

    def restore():
        # activateDocument and openDocument have different return types across client versions.
        # Prove the selected document by readback instead of treating either return as success.
        code = """
        const previous = %s;
        const editor = eda.dmt_EditorControl;
        const current = () => eda.dmt_SelectControl.getCurrentDocumentInfo();
        if ((await current())?.uuid === previous.uuid) return true;
        if (previous.tabId) await editor.activateDocument(previous.tabId);
        if ((await current())?.uuid === previous.uuid) return true;
        const tab = await editor.openDocument(previous.uuid);
        if (!tab || !await editor.waitForDocumentReady(tab)) throw Error('restore target not ready');
        if ((await current())?.uuid !== previous.uuid) throw Error('restore target differs');
        return true;
        """ % json.dumps(doc)
        session.invoke(code)

    atexit.register(restore)
    if not quiet:
        print('已记录原文档，退出时在同一会话恢复')
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['doctor', 'sessions'])
    command = parser.parse_args().command
    try:
        print(json.dumps(doctor() if command == 'doctor' else sessions(), ensure_ascii=False, indent=2))
    except CliError as error:
        sys.exit(str(error))
