"""Extract only typed diagnostics. Do not display echoed prompts, keys or server HTML."""
import json,re
import languages

def forbidden(body, headers, key='', listing=False):
    try:
        obj=json.loads(body[:65536])
    except (ValueError,RecursionError):
        obj={}
    if not isinstance(obj,dict):obj={}
    err=obj.get('error')
    if not isinstance(err,dict):err=obj
    tag=str(err.get('code') or obj.get('code') or err.get('type') or '')
    text=(tag+' '+str(err.get('message') or obj.get('message') or '')).lower()
    zh=languages.code=='zh'
    def tr(c,e):return c if zh else e
    if 'api-key restrictions' in text or 'api key restrictions' in text:
        hint=tr('密钥权限受限，请管理员核对该密钥允许调用的模型。','Check the models permitted for this API key.')
    elif any(x in text for x in ('arrearage','good standing','overdue','insufficient balance')):
        hint=tr('请管理员检查账户状态、余额和欠费情况。','Check account status and billing.')
    elif any(x in text for x in ('whitelist','allowlist','ip address','accessdenied.ip')):
        hint=tr('请管理员检查调用来源和出口 IP 白名单。','Check the source IP allowlist.')
    elif 'free tier' in text or 'free quota' in text:
        hint=tr('请管理员核对免费额度与付费使用设置。','Check free quota and billing settings.')
    elif 'not activated' in text or 'not enabled' in text or 'service_not_open' in text:
        hint=tr('请管理员确认服务或模型是否已开通。','Check service and model activation.')
    elif listing:
        hint=tr('无法获取模型列表。可手动输入模型 ID 后点“测试连接”。','Enter a model ID manually and test the connection.')
    elif 'model' in text and ('denied' in text or 'not authorized' in text):
        hint=tr('模型访问被拒绝，请核对工作空间、密钥权限和模型 ID。','Check workspace, key permissions and model ID.')
    else:
        hint=tr('请管理员核对工作空间、模型权限和账户状态。','Check workspace, model permissions and account status.')
    if not zh and languages.code!='en':hint=languages.ui_text('没有访问权限')
    details=[]
    if re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{1,63}',tag) and not tag.lower().startswith(('sk-','bearer')) and not (key and key in tag):
        details.append(tag)
    for rid in [obj.get('request_id'),obj.get('requestId'),err.get('request_id'),*headers]:
        if isinstance(rid,str) and re.fullmatch(r'[a-zA-Z0-9_-]{8,96}',rid) and not rid.lower().startswith(('sk-','bearer')) and not (key and key in rid):
            details.append('Request ID: '+rid)
            break
    return hint+('\n'+' · '.join(details) if details else '')

