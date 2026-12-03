# 양영중 오목 챔피언십 - 인터넷 배포용

1. https://github.com/new 에서 새 저장소를 만듭니다. 학생 명단은 저장소에 올리지 않습니다.
2. 이 ZIP을 풀고 server.py, index.html, requirements.txt, render.yaml 을 저장소 최상위에 업로드합니다.
3. https://dashboard.render.com 에 로그인하고 New > Web Service 를 선택하여 GitHub 저장소를 연결합니다.
4. Runtime Python, Build Command `pip install -r requirements.txt`, Start Command `gunicorn --workers 1 --threads 8 --bind 0.0.0.0:$PORT server:app` 를 설정합니다. Free 인스턴스를 선택할 수 있습니다(제공 여부 및 조건은 서비스에서 확인).
5. Deploy 후 제공되는 HTTPS 주소를 엽니다. 교사가 대회를 개설하고 학생 접속 주소 복사 버튼으로 링크를 공유합니다.

주의: 서버는 반드시 단일 worker/단일 인스턴스로 실행합니다. 경기 정보는 메모리에만 저장되므로 서버 재시작, 재배포, 무료 인스턴스 절전 시 사라질 수 있습니다. 수업 전 접속을 테스트하고 실명 대신 번호/별명을 사용하세요. 학생 이름만으로 입장하므로 신원 확인은 교사가 해야 합니다. 학교 외부 서비스 이용 및 개인정보 정책을 확인하세요. 쌍삼 판정은 기존 구현이며 정밀 검증이 필요합니다. 결승 진출 동점자는 교사가 확정합니다.
