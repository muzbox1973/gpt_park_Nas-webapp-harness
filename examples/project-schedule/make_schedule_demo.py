# -*- coding: utf-8 -*-
"""
프로젝트 일정 예시용 가상 WBS 데이터 — 실행일 기준으로 날짜를 맞춰 tasks.json 을 만든다.
  python make_demo_data.py --out demo_data          (골격 기본: config · 접속 기록 등)
  python make_schedule_demo.py demo_data            (이 스크립트: tasks.json 덮어쓰기)
팀 · 이름 · 프로젝트는 모두 가상 값. 운영 data/ 폴더에는 쓰지 않는다.
"""
import datetime, json, os, random, secrets, sys

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else 'demo_data')
if os.path.basename(OUT) == 'data':
    sys.exit('[중지] 운영 data/ 폴더에는 가상 데이터를 만들지 않습니다')
random.seed(11)
T0 = datetime.date.today()
NAMES = {'plan': ['김서준', '이하은'], 'design': ['박지아', '최도윤'], 'dev': ['정민재', '한유나', '오세훈'], 'qa': ['윤채원', '장태오']}

# (WBS, 작업명, 구분, 담당팀, 시작(오늘 기준 일), 종료(일), 진척률, 상태, 중요도)
P = {
    '쇼핑몰 리뉴얼': [
        ('1', '기획', '단계', 'plan', -62, -40, 100, '완료', '보통'),
        ('1.1', '요구사항 정의', '작업', 'plan', -62, -52, 100, '완료', '보통'),
        ('1.2', '정보구조(IA) 설계', '작업', 'plan', -55, -43, 100, '완료', '보통'),
        ('1.3', '기획 확정', '마일스톤', 'plan', -40, -40, 100, '완료', '높음'),
        ('2', '디자인', '단계', 'design', -44, -9, 100, '완료', '보통'),
        ('2.1', '메인 시안', '작업', 'design', -44, -28, 100, '완료', '보통'),
        ('2.2', '상세 화면 디자인', '작업', 'design', -30, -12, 100, '완료', '보통'),
        ('2.3', '디자인 확정', '마일스톤', 'design', -9, -9, 100, '완료', '높음'),
        ('3', '개발', '단계', 'dev', -22, 29, 45, '진행', '보통'),
        ('3.1', '프론트엔드 퍼블리싱', '작업', 'dev', -22, 10, 70, '진행', '높음'),
        ('3.2', '결제 연동', '작업', 'dev', -8, 17, 35, '진행', '긴급'),
        ('3.3', '관리자 화면', '작업', 'dev', 0, 24, 10, '진행', '보통'),
        ('3.4', '상품 데이터 이관', '작업', 'plan', -12, -2, 85, '진행', '높음'),
        ('3.5', '개발 완료', '마일스톤', 'dev', 29, 29, 0, '대기', '높음'),
        ('4', '테스트·오픈', '단계', 'qa', 31, 59, 0, '대기', '보통'),
        ('4.1', '통합 테스트', '작업', 'qa', 31, 45, 0, '대기', '보통'),
        ('4.2', '사용자 인수 테스트', '작업', 'qa', 42, 53, 0, '대기', '보통'),
        ('4.3', '서비스 오픈', '마일스톤', 'plan', 59, 59, 0, '대기', '긴급'),
    ],
    '모바일 앱 2.0': [
        ('1', '기획·디자인', '단계', 'plan', -30, 6, 80, '진행', '보통'),
        ('1.1', '사용자 인터뷰 정리', '작업', 'plan', -30, -20, 100, '완료', '보통'),
        ('1.2', '화면 흐름 설계', '작업', 'plan', -22, -8, 100, '완료', '보통'),
        ('1.3', 'UI 디자인 시스템', '작업', 'design', -12, 4, 75, '검토', '높음'),
        ('1.4', '디자인 리뷰', '마일스톤', 'design', 6, 6, 0, '대기', '높음'),
        ('2', '앱 개발', '단계', 'dev', 3, 66, 0, '대기', '보통'),
        ('2.1', '로그인·회원 모듈', '작업', 'dev', 3, 24, 0, '대기', '보통'),
        ('2.2', '푸시 알림', '작업', 'dev', 14, 38, 0, '대기', '보통'),
        ('2.3', '오프라인 모드', '작업', 'dev', 28, 59, 0, '대기', '보통'),
        ('2.4', '베타 배포', '마일스톤', 'dev', 66, 66, 0, '대기', '높음'),
    ],
    '예약 시스템 구축': [
        ('1', '구축', '단계', 'dev', -80, 9, 90, '진행', '보통'),
        ('1.1', '예약 API 개발', '작업', 'dev', -80, -35, 100, '완료', '보통'),
        ('1.2', '예약 화면 개발', '작업', 'dev', -50, -14, 100, '완료', '보통'),
        ('1.3', '보안 점검', '작업', 'qa', -10, 1, 90, '검토', '긴급'),
        ('1.4', '성능 테스트', '작업', 'qa', -6, 3, 60, '검토', '높음'),
        ('1.5', '운영 매뉴얼 작성', '작업', 'plan', -4, 7, 40, '진행', '보통'),
        ('1.6', '고객 검수', '마일스톤', 'plan', 9, 9, 0, '대기', '긴급'),
    ],
}
DETAIL = {'결제 연동': 'PG사 테스트 계정 발급 완료 — 정기결제 시나리오 추가 확인 필요',
          '보안 점검': '취약점 점검 결과 중간 등급 2건 조치 중',
          '상품 데이터 이관': '이관 대상 1만 2천 건 중 85% 완료, 옵션 데이터 정합성 확인 중'}
NOTES = {'결제 연동': [('dev', '정민재', '정기결제 테스트 카드 등록 완료'), ('plan', '김서준', '취소·부분환불 정책 문서 공유했습니다')],
         '보안 점검': [('qa', '윤채원', '중간 등급 2건 — 입력값 검증, 세션 만료 시간'), ('dev', '오세훈', '입력값 검증 수정 배포 완료, 재점검 요청')],
         'UI 디자인 시스템': [('design', '박지아', '컬러·타이포 토큰 1차안 업로드'), ('dev', '한유나', '버튼 상태(눌림·비활성) 추가 요청')]}


def iso(d, h=9):
    return datetime.datetime(d.year, d.month, d.day, h, 0, 0).strftime('%Y-%m-%dT%H:%M:%S+09:00')


items = []
for proj, rows in P.items():
    for wbs, name, kind, team, s, e, prog, status, pri in rows:
        sd, ed = T0 + datetime.timedelta(days=s), T0 + datetime.timedelta(days=e)
        who = {'teamId': team, 'name': NAMES[team][0]}
        made = min(sd, T0) - datetime.timedelta(days=3)
        notes = []
        for i, (nt, nb, tx) in enumerate(NOTES.get(name, [])):
            notes.append({'id': 'n' + secrets.token_hex(5), 'at': iso(T0 - datetime.timedelta(days=3 - i), 10 + i), 'teamId': nt, 'by': nb, 'admin': False, 'text': tx})
        items.append({
            'id': 'r' + secrets.token_hex(5), 'project': proj, 'wbs': wbs, 'name': name, 'kind': kind, 'status': status,
            'priority': pri, 'teamId': team, 'owner': random.choice(NAMES[team]) if kind != '단계' else '',
            'start': sd.isoformat(), 'end': ed.isoformat(), 'progress': prog, 'detail': DETAIL.get(name, ''), 'files': [],
            'notes': notes, 'createdAt': iso(made), 'updatedAt': iso(made), 'createdBy': who, 'updatedBy': who,
            **({'lastNoteAt': notes[-1]['at']} if notes else {}),
        })
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, 'tasks.json'), 'w', encoding='utf-8') as f:
    json.dump({'items': items, 'updatedAt': iso(T0)}, f, ensure_ascii=False, indent=1)
print('WBS 작업 %d건 → %s' % (len(items), os.path.join(OUT, 'tasks.json')))
