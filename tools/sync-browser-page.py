#!/usr/bin/env python3
"""ONE browser page for both DROP apps (the page a phone, iPhone or laptop sees without the app).
Source of truth: owodrop/ui/browser.html here. This writes the phone app's copy, Page.kt, from it.
  python3 tools/sync-browser-page.py           write ../owo-drop/.../Page.kt
  python3 tools/sync-browser-page.py --check   exit 1 if the two differ (run before every release)"""
import os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "owodrop", "ui", "browser.html")
KT = os.path.expanduser(os.environ.get("OWO_DROP_PAGE_KT", "~/Projects/owo-drop/app/src/main/java/com/owo/drop/Page.kt"))
html = open(SRC, encoding="utf-8").read().rstrip("\n")
assert '"""' not in html, 'browser.html may not contain """'
kt = ('package com.owo.drop\n\n'
      '/** The page an iPhone or laptop sees after scanning: no app needed. Same Sky Drop look as the app.\n'
      ' *  GENERATED from owo-drop-pc/owodrop/ui/browser.html by owo-drop-pc/tools/sync-browser-page.py: edit that file, not this one. */\n'
      'object Page {\n    val html = """' + html.replace("$", "${'$'}") + '"""\n}\n')
if "--check" in sys.argv:
    same = open(KT, encoding="utf-8").read() == kt
    print("in sync" if same else "OUT OF SYNC: run tools/sync-browser-page.py"); sys.exit(0 if same else 1)
open(KT, "w", encoding="utf-8").write(kt); print("wrote", KT)
