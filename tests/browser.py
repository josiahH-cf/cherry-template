"""A real Chrome on the built pages, with the standard library only.

The pages are served from docs/ on this computer, under the same folder name as the public address. Every other
address is cut off, so a test can see which one the browser wanted without anything reaching it.
Set CHROME to use a certain browser. It works on Linux and Mac.
"""
import base64
import fcntl
import functools
import http.server
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACES = ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser',
          '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
WAIT = 15
PHONE = {'width': 390, 'height': 844, 'mobile': True}
SMALL_PHONE = {'width': 320, 'height': 568, 'mobile': True}
DESKTOP = {'width': 1280, 'height': 800, 'mobile': False}
KEYS = {'Tab': 9, 'Enter': 13, ' ': 32}


def chrome():
    found = [os.environ.get('CHROME'), *map(shutil.which, PLACES),
             *sorted(map(str, Path.home().glob('.cache/ms-playwright/chromium-*/chrome-linux*/chrome')), reverse=True)]
    for path in filter(None, found):
        if Path(path).is_file():
            return path
    raise RuntimeError('These tests need Chrome or Chromium. Install one, or set CHROME to its path.')


class Site(http.server.ThreadingHTTPServer):
    """docs/ as the public site shows it, with a list of everything that was asked for."""

    def __init__(self):
        self.asked = []
        super().__init__(('127.0.0.1', 0), functools.partial(_Pages, directory=str(ROOT / 'docs')))
        self.address = f'http://127.0.0.1:{self.server_port}/cherry-template/'
        threading.Thread(target=self.serve_forever, daemon=True).start()


class _Pages(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        return super().translate_path(path.removeprefix('/cherry-template'))

    def log_message(self, *_):
        self.server.asked.append(f'{self.requestline}\n{self.headers}')


class Browser:
    def __init__(self):
        self.site, self.home = Site(), tempfile.mkdtemp(prefix='cherry-chrome-')
        self.net_log = Path(self.home, 'net.json')
        self.events, self._answers, self._id, self._one = [], queue.Queue(), 0, threading.Lock()
        to_read, self._to = os.pipe()
        self._from, to_write = os.pipe()
        ends = [fcntl.fcntl(end, fcntl.F_DUPFD, 20) for end in (to_read, to_write)]

        def connect():  # Chrome reads its orders on 3 and answers on 4
            os.dup2(ends[0], 3)
            os.dup2(ends[1], 4)
        self._chrome = subprocess.Popen(
            [chrome(), '--headless=new', '--remote-debugging-pipe', f'--user-data-dir={self.home}/profile',
             '--no-first-run', '--no-default-browser-check', '--disable-gpu', '--disable-dev-shm-usage',
             '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
             f'--log-net-log={self.net_log}', '--net-log-capture-mode=Everything', 'about:blank'],
            preexec_fn=connect, pass_fds=(3, 4), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for end in (to_read, to_write, *ends):
            os.close(end)
        threading.Thread(target=self._listen, daemon=True).start()
        self.call('Browser.grantPermissions', permissions=['clipboardReadWrite', 'clipboardSanitizedWrite'], origin=self.site.address)
        self.call('Target.setAutoAttach', autoAttach=True, waitForDebuggerOnStart=True, flatten=True)

    def _listen(self):
        with os.fdopen(self._from, 'rb') as stream:
            rest = b''
            while data := stream.read1(65536):
                *whole, rest = (rest + data).split(b'\0')
                for message in map(json.loads, whole):
                    if 'id' in message:
                        self._answers.put(message)
                    else:
                        self.events.append(message)
                        if message['method'] == 'Target.attachedToTarget':
                            session = message['params']['sessionId']
                            for method in ('Network.enable', 'Page.enable', 'Runtime.runIfWaitingForDebugger'):
                                self._send(method, {}, session)

    def _send(self, method, params, session=None):
        with self._one:
            self._id += 1
            message = {'id': self._id, 'method': method, 'params': params, **({'sessionId': session} if session else {})}
            os.write(self._to, json.dumps(message).encode() + b'\0')
            return self._id

    def call(self, method, session=None, **params):
        mine = self._send(method, params, session)
        while True:
            answer = self._answers.get(timeout=WAIT)
            if answer['id'] == mine:
                if 'error' in answer:
                    raise RuntimeError(f'{method}: {answer["error"]["message"]}')
                return answer['result']

    def requests(self, session=None):
        """Everything a page wanted to load or send: the address, the headers and the content."""
        return [e['params'] for e in self.events if e['method'] in ('Network.requestWillBeSent', 'Network.webSocketCreated')
                and (session is None or e['sessionId'] == session)]

    def tabs(self):
        """The pages this browser has opened, in order."""
        return [e['params'] for e in self.events if e['method'] == 'Target.attachedToTarget'
                and e['params']['targetInfo']['type'] == 'page']

    def open(self, page='', screen=DESKTOP):
        before = len(self.tabs())
        self.call('Target.createTarget', url='about:blank')
        tab = Page(self, until(lambda: self.tabs()[before:])[0]['sessionId'], screen)
        tab.go(self.site.address + page)
        return tab

    def close(self):
        try:
            self.call('Browser.close')
        except (RuntimeError, queue.Empty, OSError):
            self._chrome.kill()
        self._chrome.wait(WAIT)
        self.site.shutdown()
        self.site.server_close()

    def on_disk(self, word):
        """Files that the closed browser left behind with this word in them, its network log among them."""
        kinds = [word.encode(), word.encode('utf-16-le')]
        return [str(f.relative_to(self.home)) for f in Path(self.home).rglob('*')
                if f.is_file() and any(kind in f.read_bytes() for kind in kinds)]

    def forget(self):
        shutil.rmtree(self.home, ignore_errors=True)


def until(look, wait=WAIT):
    end = time.time() + wait
    while not (found := look()):
        if time.time() > end:
            raise AssertionError('It did not happen in time.')
        time.sleep(.02)
    return found


class Page:
    def __init__(self, browser, session, screen):
        self.browser, self.session, self.screen = browser, session, screen
        self.call('Emulation.setDeviceMetricsOverride', deviceScaleFactor=2, **screen)
        self.call('Emulation.setTouchEmulationEnabled', enabled=screen['mobile'])

    def call(self, method, **params):
        return self.browser.call(method, self.session, **params)

    def go(self, address):
        self._loads(lambda: self.call('Page.navigate', url=address))

    def _loads(self, act):
        seen = len(self.browser.events)
        act()
        until(lambda: any(e['method'] == 'Page.loadEventFired' and e.get('sessionId') == self.session
                          for e in self.browser.events[seen:]))

    def follow(self, selector):
        self._loads(lambda: self.press(selector))

    def js(self, code):
        done = self.call('Runtime.evaluate', expression=code, returnByValue=True, awaitPromise=True, userGesture=False)
        if 'exceptionDetails' in done:
            raise RuntimeError(done['exceptionDetails'].get('exception', {}).get('description', 'script error'))
        return done['result'].get('value')

    def text(self, selector):
        return self.js(f'document.querySelector({json.dumps(selector)}).innerText')

    def value(self, selector):
        return self.js(f'document.querySelector({json.dumps(selector)}).value')

    def visible(self, selector):
        return self.js(f'document.querySelector({json.dumps(selector)}).checkVisibility({{visibilityProperty:true,opacityProperty:true}})')

    def press(self, selector):
        """A finger on a phone, a mouse on a desktop."""
        box = self.js(f'''(()=>{{const e=document.querySelector({json.dumps(selector)});
            e.scrollIntoView({{block:"center"}});const r=e.getBoundingClientRect();
            return {{x:r.x+r.width/2,y:r.y+r.height/2}}}})()''')
        if self.screen['mobile']:
            self.call('Input.dispatchTouchEvent', type='touchStart', touchPoints=[box])
            self.call('Input.dispatchTouchEvent', type='touchEnd', touchPoints=[])
        else:
            for kind in ('mousePressed', 'mouseReleased'):
                self.call('Input.dispatchMouseEvent', type=kind, button='left', clickCount=1, **box)

    def key(self, key, shift=False):
        code, text = KEYS.get(key, 0), {'Enter': '\r', 'Tab': ''}.get(key, key)
        about = {'key': key, 'windowsVirtualKeyCode': code, 'modifiers': 8 if shift else 0}
        self.call('Input.dispatchKeyEvent', type='keyDown', **about, **({'text': text} if text else {}))
        self.call('Input.dispatchKeyEvent', type='keyUp', **about)

    def type(self, text):
        for letter in text:
            self.key('Enter' if letter == '\n' else letter)

    def paste(self, selector, text):
        """Replace what is in a field, as pasting does."""
        self.js(f'(()=>{{const e=document.querySelector({json.dumps(selector)});e.focus();e.select()}})()')
        if text:
            self.call('Input.insertText', text=text)
        else:
            self.js('document.execCommand("delete")')

    def forget_copy(self):
        self.call('Page.bringToFront')
        self.js('navigator.clipboard.writeText("something else")')

    def clipboard(self):
        self.call('Page.bringToFront')
        return self.js('navigator.clipboard.readText()').replace('\r\n', '\n')

    def picture(self, path, whole=False):
        shot = self.call('Page.captureScreenshot', format='png', captureBeyondViewport=whole)
        Path(path).write_bytes(base64.b64decode(shot['data']))
