# -*- coding: utf-8 -*-
"""
관리자 비밀번호 설정 — api/_admin.php 에 PBKDF2 해시만 저장한다 (평문은 어디에도 남기지 않음)
  python set_admin_password.py              (입력창에서 두 번 입력)
  python set_admin_password.py --stdin      (표준입력 첫 줄 — 자동화/테스트용)

· api/app.php 와 dev_server.py 가 같은 파일을 읽는다.
· 비밀번호를 바꾸면 '관리자 PC 저장'(자동 관리자 접속)이 모두 풀린다.
· api/_admin.php 는 .gitignore 대상. NAS ZIP 에는 build_nas_zip.py 가 포함시킨다.
"""
import getpass, hashlib, os, secrets, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'api', '_admin.php')

if '--stdin' in sys.argv:
    pw = sys.stdin.readline().rstrip('\r\n')
    pw2 = pw
else:
    pw = getpass.getpass('새 관리자 비밀번호 (8자 이상): ')
    pw2 = getpass.getpass('한 번 더 입력: ')
if pw != pw2:
    sys.exit('[중지] 두 입력이 다릅니다')
if len(pw) < 8:
    sys.exit('[중지] 8자 이상 입력하세요')
salt = secrets.token_hex(16)
h = 'pbkdf2$100000$%s$%s' % (salt, hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), 100000, 32).hex())
with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
    f.write("<?php\n// 관리자 비밀번호 해시 (PBKDF2-SHA256) — set_admin_password.py 로 생성. 평문 없음, 직접 수정 금지\nreturn '%s';\n" % h)
print('[OK] api/_admin.php 저장 — 관리자 PC 저장(자동 접속)은 모두 초기화됩니다')
