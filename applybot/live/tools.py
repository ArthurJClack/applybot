"""MCP tools that let Claude see and edit the application form that is open in your own browser."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from applybot.live.bridge import DEFAULT_PORT, LiveBridge

EXTENSION_DIR = Path(__file__).parent / "extension"
_bridge: LiveBridge | None = None


def bridge(context: Callable[[], tuple]) -> LiveBridge:
    global _bridge
    if _bridge is None:
        _bridge = LiveBridge(context)
    return _bridge


def register(tool: Callable, context: Callable[[], tuple]) -> None:
    """Add the live_* tools. `tool` is the MCP tool decorator, `context` returns (cfg, profile, db)."""

    def _port(cfg) -> int:
        return int((cfg.get("live") or {}).get("port", DEFAULT_PORT))

    def _up() -> LiveBridge:
        b = bridge(context)
        if not b.server:
            b.start(_port(context()[0]))
        return b

    @tool
    def live_start(launch_firefox: bool = False, background: bool = False) -> dict:
        """Start live apply: forms are filled in Firefox through the ApplyBot Live extension. Returns whether the
        extension has connected. Safe to call again; a queue saved before a restart is resumed.
        background=True runs the queue in ApplyBot's OWN hidden (headless) Firefox with its own profile: your
        Firefox window and screen are left alone and it keeps going while the PC is locked. Only for sites that
        need no sign-in (Greenhouse, Lever, Ashby, Workable); account sites still need your own Firefox.
        launch_firefox=True (normal mode) relaunches your Firefox with the extension when it isn't connected."""
        b = _up()
        import os, subprocess, sys, time
        resumed = launched = None
        tools_dir = EXTENSION_DIR.parents[2] / "tools"

        def run(script):
            if sys.platform == "win32" and script.exists():
                subprocess.Popen(["powershell", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                                 creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0), cwd=str(tools_dir.parent))
                return str(script)
            return None

        b.background = bool(background)
        if background:
            if time.time() - b.bg_seen > 30:
                launched = run(tools_dir / "start_firefox_background.ps1")
                for _ in range(40):            # headless Firefox + web-ext take a little while the first time
                    if time.time() - b.bg_seen < 10:
                        break
                    time.sleep(2)
        elif time.time() - b.last_seen >= 30 and launch_firefox:
            # tools/start_firefox.ps1 closes Firefox and reopens it on your normal profile with ApplyBot loaded
            launched = run(tools_dir / "start_firefox.ps1")
            time.sleep(20)
        if b.queue and (not b.pages or background):   # restored queue, nothing open: start it
            resumed = b.open_jobs(list(b.queue))
        return {"resumed": resumed, "launched_firefox": launched, "background": b.background,
                "listening": f"127.0.0.1:{b.port}", "extension_folder": str(EXTENSION_DIR),
                "extension_connected": time.time() - (b.bg_seen if background else b.last_seen) < 30,
                "install": "Firefox: open about:debugging#/runtime/this-firefox -> Load Temporary Add-on -> pick "
                           "manifest.json in extension_folder. It stays until Firefox restarts."}

    @tool
    def live_open(job_ids: list[str]) -> dict:
        """Queue jobs for live apply and open the first one in the user's default browser. The extension fills each
        form; the user reviews, signs in if needed, and clicks submit. The confirmation page marks the job applied,
        saves any answers the user typed by hand, and opens the next job in the same tab."""
        return _up().open_jobs(job_ids)

    @tool
    def live_status() -> dict:
        """What is on the live form right now: every field with its current value, which required ones are still
        empty, the matched job, and recent activity. Use it to see what the user is stuck on."""
        b = _up()
        page = b.current()
        if not page:
            return {"form": None, "queued": len(b.queue), "log": b.log[-10:],
                    "note": "no form reported yet - is the extension loaded and a job page open?"}
        need = set(page["unresolved"])
        return {"url": page["url"], "job": page["job"], "queued": len(b.queue), "log": b.log[-10:],
                "fields": [{"key": f["key"], "label": f.get("label"), "kind": f.get("kind"), "value": f.get("value"),
                            "options": (f.get("options") or [])[:25], "needs_answer": f["key"] in need,
                            "category": page["categories"].get(f["key"])} for f in page["fields"]]}

    @tool
    def live_fill(values: dict[str, str], confirmed_by_user: bool = False) -> dict:
        """Type answers into the live form, keyed by field label or key (as shown by live_status). The page updates within
        a couple of seconds. Password and file fields are refused. Legal, EEO, work-authorization and consent
        answers are refused unless the user gave that exact answer and you pass confirmed_by_user=True."""
        return _up().set_fields(values, confirmed_by_user)

    @tool
    def live_add(job_ids: list[str], front: bool = False) -> dict:
        """Add jobs to the running live-apply queue without opening another window. front=True puts them next in
        line (in the order given) ahead of what is already queued; otherwise they go at the end."""
        return _up().add_jobs(job_ids, front)

    @tool
    def live_auto_submit(on: bool) -> dict:
        """Turn auto-submit on or off for live apply. When on, a form is submitted automatically ONLY when every
        required field is filled and there is no CAPTCHA, after a 5-second countdown the user can cancel. Only turn
        it on when the user has asked for ApplyBot to submit for them."""
        b = _up()
        b.auto_submit = bool(on)
        return {"auto_submit": b.auto_submit}

    @tool
    def live_needs_you(job_id: str = "", reason: str = "") -> dict:
        """The list of jobs waiting on the user (essay uploads, questions only they can answer), with links.
        Pass job_id and reason to add one; jobs drop off by themselves once applied."""
        up = _up()
        return {"needs_you": up.add_needs_you(job_id, reason) if job_id else up.needs_you()}

    @tool
    def live_reload_extension() -> dict:
        """Make the ApplyBot Live Firefox extension reload itself (to pick up new extension code after a git pull),
        then reload the job tabs it was running on. Takes up to ~5 seconds to be picked up."""
        return _up().control("0", {"action": "reload_extension"})

    @tool
    def live_dashboard() -> dict:
        """Open the live dashboard (what ApplyBot is doing right now, the queue, and today's count) in a new window."""
        b = _up()
        url = f"http://127.0.0.1:{b.port}/live/"
        b._open(url)
        return {"opened": url}

    @tool
    def live_project_links(links: list[str]) -> dict:
        """Save the links to give whenever an application asks for projects / portfolio / other links."""
        return _up().save_project_links(links)

