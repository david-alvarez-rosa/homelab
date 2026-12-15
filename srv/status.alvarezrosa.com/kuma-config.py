import inspect
import os
import requests
from uptime_kuma_api import UptimeKumaApi, MonitorType, NotificationType


class KumaApi(UptimeKumaApi):
    def get_status_page(self, slug):
        r1 = self._call("getStatusPage", slug)
        r2 = requests.get(f"{self.url}/api/status-page/{slug}", timeout=self.timeout).json()
        self._live_config = {**r1["config"], **r2["config"]}
        known = inspect.signature(UptimeKumaApi._build_status_page_data).parameters
        config = {k: v for k, v in self._live_config.items() if k in known}
        return {**config, "incident": None,
                "publicGroupList": r2["publicGroupList"], "maintenanceList": r2["maintenanceList"]}

    def _build_status_page_data(self, *args, **kwargs):
        slug, config, icon, groups = super()._build_status_page_data(*args, **kwargs)
        return slug, {**getattr(self, "_live_config", {}), **config}, icon, groups

    def _build_monitor_data(self, *args, **kwargs):
        return {"conditions": "[]", **super()._build_monitor_data(*args, **kwargs)}


URL = "http://127.0.0.1:3011"
USER = os.environ["KUMA_USER"]
PW = os.environ["KUMA_PASS"]
TITLE = "Homelab Status"
SLUG = "main"

api = KumaApi(URL)
api.login(USER, PW)
existing = {m["name"]: m["id"] for m in api.get_monitors()}
for old, new in (("LTE modem (GB)", "LTE Digi (GB)"), ("LTE tunnel (wg1)", "LTE tunnel Digi"), ("LTE tunnel Digi (wg1)", "LTE tunnel Digi"), ("LTE tunnel Lowi (wg2)", "LTE tunnel Lowi")):
    if old in existing:
        api.edit_monitor(existing[old], name=new)
        existing[new] = existing.pop(old)

if "dhevt6e4rtgbtr3jh53xrpwmgtilkah6nyjujocsspssrsexc7omxhid.onion" in existing:
    api.edit_monitor(existing["dhevt6e4rtgbtr3jh53xrpwmgtilkah6nyjujocsspssrsexc7omxhid.onion"], accepted_statuscodes=["300-399"], maxredirects=0)

NOTIFY = "Email — david@alvarezrosa.com"
notifications = {n["name"]: n["id"] for n in api.get_notifications()}
if NOTIFY not in notifications:
    notifications[NOTIFY] = api.add_notification(
        name=NOTIFY,
        type=NotificationType.SMTP,
        isDefault=True,
        applyExisting=True,
        smtpHost="host.docker.internal",
        smtpPort=25,
        smtpSecure="",
        smtpIgnoreTLSError=True,
        smtpFrom="Uptime Kuma <kuma@alvarezrosa.com>",
        smtpTo="david@alvarezrosa.com",
    )["id"]

def ensure(name, **kw):
    if name in existing:
        return existing[name]
    if kw.get("type") in (MonitorType.HTTP, MonitorType.KEYWORD):
        kw.setdefault("interval", 300)
        kw.setdefault("maxretries", 3)
    kw.setdefault("interval", 1800)
    kw.setdefault("notificationIDList", [notifications[NOTIFY]])
    existing[name] = api.add_monitor(name=name, **kw)["monitorID"]
    return existing[name]

g_sites = ensure("Sites", type=MonitorType.GROUP)
g_api = ensure("APIs", type=MonitorType.GROUP)
g_mail = ensure("Mail", type=MonitorType.GROUP)
g_infra = ensure("Infrastructure", type=MonitorType.GROUP)
g_mirrors = ensure("Mirrors", type=MonitorType.GROUP)

OK = ["200-299"]
API = ["200-299", "400-499"]

sites = [
    ensure("unwall.app", type=MonitorType.HTTP, url="https://unwall.app", parent=g_sites, accepted_statuscodes=OK),
    ensure("live.unwall.app", type=MonitorType.HTTP, url="https://live.unwall.app", parent=g_sites, accepted_statuscodes=OK),
    ensure("david.alvarezrosa.com", type=MonitorType.HTTP, url="https://david.alvarezrosa.com", parent=g_sites, accepted_statuscodes=OK),
    ensure("dalvrosaxg5lmevb72jfblxqamcpku7gfmo7megnm4mbxx5v7frmzrqd.onion", type=MonitorType.HTTP, url="http://host.docker.internal:8080", parent=g_sites, accepted_statuscodes=OK, headers='{"Host": "dalvrosaxg5lmevb72jfblxqamcpku7gfmo7megnm4mbxx5v7frmzrqd.onion"}'),
    ensure("dhevt6e4rtgbtr3jh53xrpwmgtilkah6nyjujocsspssrsexc7omxhid.onion", type=MonitorType.HTTP, url="http://host.docker.internal:8080", parent=g_sites, accepted_statuscodes=["300-399"], maxredirects=0, headers='{"Host": "dhevt6e4rtgbtr3jh53xrpwmgtilkah6nyjujocsspssrsexc7omxhid.onion"}'),
    ensure("unwallrr5ydncrpmg7sz5cpk65mjipirje5ynbz3hawtmkfdhksnx2yd.onion", type=MonitorType.HTTP, url="http://host.docker.internal:8081", parent=g_sites, accepted_statuscodes=OK, headers='{"Host": "unwallrr5ydncrpmg7sz5cpk65mjipirje5ynbz3hawtmkfdhksnx2yd.onion"}'),
    ensure("213.32.19.229", type=MonitorType.HTTP, url="https://213.32.19.229/", parent=g_sites, accepted_statuscodes=OK),
    ensure("david.alvarezrosa.com/tres-en-raya", type=MonitorType.HTTP, url="https://david.alvarezrosa.com/tres-en-raya/", parent=g_sites, accepted_statuscodes=OK),
    ensure("david.alvarezrosa.com/dn", type=MonitorType.HTTP, url="https://david.alvarezrosa.com/dn/", parent=g_sites, accepted_statuscodes=OK),
    ensure("david.alvarezrosa.com/pasatiempos-dn", type=MonitorType.HTTP, url="https://david.alvarezrosa.com/pasatiempos-dn/", parent=g_sites, accepted_statuscodes=OK),
    ensure("analytics.alvarezrosa.com", type=MonitorType.HTTP, url="https://analytics.alvarezrosa.com", parent=g_sites, accepted_statuscodes=OK),
    ensure("chat.alvarezrosa.com", type=MonitorType.KEYWORD, url="https://chat.alvarezrosa.com/", keyword="<title>Element</title>", parent=g_sites, accepted_statuscodes=OK),
    ensure("chat.alvarezmagan.com", type=MonitorType.KEYWORD, url="https://chat.alvarezmagan.com/", keyword="<title>Element</title>", parent=g_sites, accepted_statuscodes=OK),
    ensure("matrix.alvarezrosa.com", type=MonitorType.KEYWORD, url="https://matrix.alvarezrosa.com/_matrix/client/versions", keyword='"versions"', parent=g_sites, accepted_statuscodes=OK),
    ensure("irc.alvarezrosa.com", type=MonitorType.KEYWORD, url="https://irc.alvarezrosa.com/", keyword="<title>ZNC - Web Frontend</title>", parent=g_sites, accepted_statuscodes=OK),
    ensure("cloud.alvarezrosa.com", type=MonitorType.KEYWORD, url="https://cloud.alvarezrosa.com/status.php", keyword='"installed":true', parent=g_sites, accepted_statuscodes=OK),
    ensure("cloud.alvarezmagan.com", type=MonitorType.KEYWORD, url="https://cloud.alvarezmagan.com/status.php", keyword='"installed":true', parent=g_sites, accepted_statuscodes=OK),
    ensure("mail.alvarezrosa.com", type=MonitorType.HTTP, url="https://mail.alvarezrosa.com", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("meet.alvarezrosa.com", type=MonitorType.HTTP, url="https://meet.alvarezrosa.com", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("share.alvarezrosa.com", type=MonitorType.HTTP, url="https://share.alvarezrosa.com", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("mail.alvarezmagan.com", type=MonitorType.HTTP, url="https://mail.alvarezmagan.com", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("meet.alvarezmagan.com", type=MonitorType.HTTP, url="https://meet.alvarezmagan.com", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("share.alvarezmagan.com", type=MonitorType.HTTP, url="https://share.alvarezmagan.com", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("cloud.relevo.now", type=MonitorType.KEYWORD, url="https://cloud.relevo.now/status.php", keyword='"installed":true', parent=g_sites, accepted_statuscodes=OK),
    ensure("mail.relevo.now", type=MonitorType.HTTP, url="https://mail.relevo.now", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("meet.relevo.now", type=MonitorType.HTTP, url="https://meet.relevo.now", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("share.relevo.now", type=MonitorType.HTTP, url="https://share.relevo.now", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("beta.alvarezrosa.com", type=MonitorType.HTTP, url="https://beta.alvarezrosa.com", parent=g_sites, accepted_statuscodes=["200-299", "401"]),
    ensure("recomprehension.com", type=MonitorType.HTTP, url="https://recomprehension.com", parent=g_sites, accepted_statuscodes=OK),
    ensure("relevo.now", type=MonitorType.KEYWORD, url="https://relevo.now", keyword="<title>Relevo", parent=g_sites, accepted_statuscodes=OK),
    ensure("app.relevo.now", type=MonitorType.KEYWORD, url="https://app.relevo.now/api/v1/utils/health-check/", keyword="true", parent=g_sites, accepted_statuscodes=OK),
    ensure("analytics.relevo.now", type=MonitorType.HTTP, url="https://analytics.relevo.now", parent=g_sites, accepted_statuscodes=OK),
    ensure("www.relevo.now", type=MonitorType.HTTP, url="https://www.relevo.now", parent=g_sites, maxredirects=0, accepted_statuscodes=["301"]),
    ensure("beta.relevo.now", type=MonitorType.KEYWORD, url="https://beta.relevo.now", keyword="<title>Relevo", parent=g_sites, accepted_statuscodes=OK),
    ensure("app-beta.relevo.now", type=MonitorType.KEYWORD, url="https://app-beta.relevo.now/api/v1/utils/health-check/", keyword="true", parent=g_sites, accepted_statuscodes=OK),
]
apis = [
    ensure("api.alvarezrosa.com", type=MonitorType.HTTP, url="https://api.alvarezrosa.com", parent=g_api, accepted_statuscodes=API),
    ensure("api.unwall.app", type=MonitorType.HTTP, url="https://api.unwall.app", parent=g_api, accepted_statuscodes=API),
]
mirrors = [
    ensure("direct.unwall.app", type=MonitorType.KEYWORD, url="https://direct.unwall.app", keyword="direct.api.unwall.app", parent=g_mirrors, accepted_statuscodes=OK),
    ensure("direct.live.unwall.app", type=MonitorType.HTTP, url="https://direct.live.unwall.app", parent=g_mirrors, accepted_statuscodes=OK),
    ensure("direct.api.unwall.app", type=MonitorType.KEYWORD, url="https://direct.api.unwall.app/bootstrap", keyword="{", parent=g_mirrors, accepted_statuscodes=OK),
    ensure("direct.david.alvarezrosa.com", type=MonitorType.HTTP, url="https://direct.david.alvarezrosa.com", parent=g_mirrors, accepted_statuscodes=OK),
    ensure("direct.relevo.now", type=MonitorType.KEYWORD, url="https://direct.relevo.now", keyword="<title>Relevo", parent=g_mirrors, accepted_statuscodes=OK),
    ensure("direct.app.relevo.now", type=MonitorType.KEYWORD, url="https://direct.app.relevo.now/api/v1/utils/health-check/", keyword="true", parent=g_mirrors, accepted_statuscodes=OK),
    ensure("direct.analytics.relevo.now", type=MonitorType.HTTP, url="https://direct.analytics.relevo.now", parent=g_mirrors, accepted_statuscodes=OK),
    ensure("direct.beta.relevo.now", type=MonitorType.KEYWORD, url="https://direct.beta.relevo.now", keyword="<title>Relevo", parent=g_mirrors, accepted_statuscodes=OK),
    ensure("direct.app-beta.relevo.now", type=MonitorType.KEYWORD, url="https://direct.app-beta.relevo.now/api/v1/utils/health-check/", keyword="true", parent=g_mirrors, accepted_statuscodes=OK),
]
mail = [
    ensure("Mail — Inbound (SMTP)", type=MonitorType.PORT, hostname="host.docker.internal", port=25, parent=g_mail),
    ensure("Mail — Submission", type=MonitorType.PORT, hostname="host.docker.internal", port=465, parent=g_mail),
    ensure("Mail — IMAP", type=MonitorType.PORT, hostname="host.docker.internal", port=993, parent=g_mail),
    ensure("Mail — rspamd", type=MonitorType.PUSH, parent=g_mail),
    ensure("Mail — Outlook delivery", type=MonitorType.PUSH, parent=g_mail, interval=23400),
]
infra = [ensure("SSH", type=MonitorType.PORT, hostname="host.docker.internal", port=22, parent=g_infra)]
infra.append(ensure("ssh.alvarezrosa.com", type=MonitorType.PORT, hostname="ssh.alvarezrosa.com", port=22, parent=g_infra, url="ssh://ssh.alvarezrosa.com"))
api.edit_monitor(existing["ssh.alvarezrosa.com"], url="ssh://ssh.alvarezrosa.com")
infra.append(ensure("tunnel.alvarezrosa.com", type=MonitorType.HTTP, url="https://tunnel.alvarezrosa.com", parent=g_infra, accepted_statuscodes=["200-299", "404"]))
infra.append(ensure("Talk TURN (coturn)", type=MonitorType.PORT, hostname="host.docker.internal", port=3478, parent=g_infra))
infra.append(ensure("talk.alvarezrosa.com (TURN)", type=MonitorType.PORT, hostname="talk.alvarezrosa.com", port=3478, parent=g_infra))
infra.append(ensure("IRC bouncer (ZNC)", type=MonitorType.PORT, hostname="host.docker.internal", port=6697, parent=g_infra))
infra.append(ensure("irc.alvarezrosa.com (IRC)", type=MonitorType.PORT, hostname="irc.alvarezrosa.com", port=6697, parent=g_infra))
infra.append(ensure("GitHub runner", type=MonitorType.PUSH, parent=g_infra))
infra.append(ensure("fail2ban", type=MonitorType.PUSH, parent=g_infra))
infra.append(ensure("LTE tunnel Digi", type=MonitorType.PUSH, parent=g_infra))
infra.append(ensure("LTE tunnel Lowi", type=MonitorType.PUSH, parent=g_infra))
infra.append(ensure("UnWall bridge", type=MonitorType.PORT, hostname="200.234.78.205", port=443, interval=300, maxretries=3, parent=g_infra))
infra.append(ensure("UnWall tunnel", type=MonitorType.PUSH, parent=g_infra))
infra.append(ensure("LTE Digi proxy", type=MonitorType.PUSH, parent=g_infra))
infra.append(ensure("LTE Lowi proxy", type=MonitorType.PUSH, parent=g_infra))
infra.append(ensure("Network — internet", type=MonitorType.PING, hostname="1.1.1.1", parent=g_infra))
infra.append(ensure("Backup — restic", type=MonitorType.PUSH, parent=g_infra, interval=93600))

host = [ensure(label, type=MonitorType.PUSH, parent=g_infra) for label in ("CPU (% used)", "RAM (% used)", "Disk (% used)", "CPU temp (°C)", "Ethernet (GB)", "LTE Digi (GB)", "LTE Lowi (GB)")]

def entries(ids):
    return [{"id": i, "sendUrl": True} for i in ids]

if SLUG not in {p["slug"] for p in api.get_status_pages()}:
    api.add_status_page(SLUG, TITLE)

api.save_status_page(
    SLUG,
    title=TITLE,
    description="System and service status",
    theme="auto",
    published=True,
    showTags=False,
    showPoweredBy=False,
    footerText="Free as in freedom",
    customCSS="body {\n  \n}\n",
    publicGroupList=[
        {"name": "Sites", "monitorList": entries(sites)},
        {"name": "APIs", "monitorList": entries(apis)},
        {"name": "Mirrors", "monitorList": entries(mirrors)},
        {"name": "Mail", "monitorList": entries(mail)},
        {"name": "Infrastructure", "monitorList": entries(infra + host)},
    ],
)
print("done:", TITLE)
api.disconnect()
