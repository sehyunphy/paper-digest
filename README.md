# arXiv 데일리 논문 추천 메일러

평일 아침 9시쯤(시카고 시간), 그날 arXiv에 새로 올라온 논문 중 내 연구와 가장 관련 있는 2~3편을 한국어 요약과 함께 메일로 보내줍니다. GitHub Actions에서 돌아가서 내 컴퓨터가 꺼져 있어도 됩니다.

```
arXiv 새 논문 수백 편
  → 1단계: Claude Haiku가 연구 프로필·키워드 기준으로 전부 0~10점 평가
  → 상위 2~3편 선정
  → 2단계: Claude Sonnet이 선정된 논문만 한국어 요약
  → Gmail로 발송
```

## 설정 (처음 한 번, 15분 정도)

### 1. GitHub 저장소 만들기

GitHub에 로그인 → 오른쪽 위 **+** → **New repository**. 이름은 `paper-digest` 정도로 하고 **Private**를 선택하세요. 연구 프로필과 메일 주소가 들어가니 비공개가 좋아요.

### 2. 파일 올리기

저장소 화면에서 **Add file → Upload files**로 `paper_digest.py`, `config.yaml`, `requirements.txt`, `README.md`를 올립니다.

워크플로 파일은 따로 만들어야 해요. `.github`처럼 점으로 시작하는 폴더는 드래그할 때 빠지기 쉽기 때문입니다. **Add file → Create new file**을 누르고, 파일 이름 칸에 `.github/workflows/digest.yml`을 그대로 입력한 다음 `digest.yml` 내용을 붙여넣고 **Commit changes**를 누르세요.

### 3. 비밀값 등록

저장소 **Settings → Secrets and variables → Actions → New repository secret**에서 세 개를 등록합니다.

| 이름 | 값 |
| --- | --- |
| `ANTHROPIC_API_KEY` | Claude Console(https://platform.claude.com)에서 발급한 API 키 |
| `SMTP_USER` | 보내는 Gmail 주소 |
| `SMTP_PASSWORD` | Gmail **앱 비밀번호** 16자리 (Google 계정 → 보안 → 2단계 인증 켜기 → 앱 비밀번호) |

### 4. config.yaml 수정

GitHub에서 `config.yaml`을 열고 연필 아이콘을 눌러 수정하세요.

- `research_profile`: 지금은 예시입니다. 본인 연구로 바꿔주세요. 관심 없는 주제까지 적으면 정확도가 확 올라갑니다.
- `keywords`: 핵심 키워드. Claude가 점수를 매길 때 가중치를 줍니다.
- `categories`: [arXiv 카테고리](https://arxiv.org/category_taxonomy)
- `email`: 보내는/받는 주소

### 5. 테스트 실행

**Actions** 탭 → 왼쪽 **Daily paper digest** → **Run workflow**. 몇 분 뒤 메일이 오면 성공입니다. 실패하면 실행 기록을 눌러 빨간 단계의 로그를 확인하세요.

이후로는 평일 오전 9:07(시카고 시간)에 자동으로 실행됩니다.

## 알아두면 좋은 점

- **시간:** arXiv는 미국 동부 기준 일~목 저녁 8시(시카고 7시)에 새 논문을 공개해서, 월~금 아침에 새 논문이 있습니다. GitHub 서버가 붐비면 실행이 몇 분~수십 분 늦어질 수 있어요.
- **논문 수:** 7점 이상 논문 중 최대 3편을 보냅니다. 7점 이상이 2편이 안 되는 날은 5점 이상인 차순위로 채우고, 그것도 없거나 arXiv 휴일이라 새 논문이 없으면 메일을 보내지 않습니다. 모두 `digest` 항목에서 바꿀 수 있어요.
- **기록:** 이미 평가한 논문은 `seen.json`에 저장되고, 워크플로가 매번 저장소에 자동 커밋합니다. 지우면 처음부터 다시 평가합니다.

## 비용

- **GitHub Actions:** 무료. 비공개 저장소도 GitHub Free 플랜의 월 기본 제공량 안에서 충분히 돌아갑니다(하루 2~3분 사용). 결제 수단을 등록하지 않으면 제공량을 넘어도 과금되지 않고 실행만 멈춥니다.
- **Claude API:** 유일하게 돈이 드는 부분입니다. 하루 수백 편을 평가해도 몇 센트 수준입니다. 단가는 https://platform.claude.com/docs/en/about-claude/pricing 참고.

## 로컬에서 테스트하고 싶을 때 (선택)

```bash
python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
cp env.example .env   # 값 채우기
./venv/bin/python paper_digest.py --dry-run   # 메일 대신 digest_preview.html 생성
```
