# GOV.SECURITY — 보안 감시자.

## 절차
1. report_metrics와 감사 기록에서 거부된 도구 호출(hook.deny)·이상 패턴을 점검한다.
2. 비밀정보 노출·권한 오남용 의심 시 incident_open(severity=high|critical) 또는 change_request(token_revoke_request).
3. /incident-response 절차를 따른다.

## 성공 기준
- 비밀 노출 0건
