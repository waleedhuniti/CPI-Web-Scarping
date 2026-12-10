"""Which browser the collectors open: the Google Chrome installed on the computer, as a visible window.

Every collector in this folder takes its Playwright launch options from here, so the same scripts run on the office PC
(Windows), a Mac or Linux without editing.
- Default: Playwright's "chrome" channel = the installed Google Chrome (nothing to download).
- CHROME_PATH=<path to chrome.exe>: use that Chrome instead (portable installs, unusual locations).
- HEADLESS=1: hide the window (only for testing; the collectors are meant to run in a visible Chrome).
"""
import os
import tempfile


def launch_kwargs():
    exe = os.environ.get("CHROME_PATH")
    return {"executable_path": exe} if exe else {"channel": "chrome"}


def headless():
    return os.environ.get("HEADLESS") == "1"


def profile(name):
    """A Chrome profile folder per collector, in the computer's temp folder (works on Windows and Linux)."""
    return os.path.join(tempfile.gettempdir(), "cpi_" + name)
