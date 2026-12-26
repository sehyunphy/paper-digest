# arXiv 데일리 논문 추천 메일러

평일 아침 9시쯤(시카고 시간), 그날 arXiv에 새로 올라온 논문 중 **주제마다 2~3편**을 골라 영어 요약과 한국어 번역을 함께 메일로 보내줍니다. 같은 내용이 홈페이지에도 날짜별로 쌓이고, 홈페이지에서 주제와 키워드를 고치면 다음 날 아침부터 반영됩니다. 모두 GitHub Actions에서 돌아가서 내 컴퓨터가 꺼져 있어도 됩니다.

```
topics.yaml의 주제마다
  arXiv에서 해당 카테고리 + 키워드로 새 논문 검색
  → 1단계: Claude Haiku가 그 주제 기준으로 0~10점 평가
  → 상위 2~3편 선정
  → 2단계: Claude Sonnet이 영어 요약 + 한국어 번역, 내일 써볼 키워드 2~3개 제안
→ Gmail로 발송, site/data/에 기록 저장
→ 홈페이지(GitHub Pages)에 자동 업로드
```

## 파일 구성

| 파일 | 역할 |
| --- | --- |
| `paper_digest.py` | 논문 수집, 평가, 요약, 메일 발송, 기록 저장 |
| `topics.py` | 주제 검사, 주제 변경 요청 처리, 홈페이지 파일 조립 |
| `topics.yaml` | 추천 주제와 키워드 (홈페이지에서 고치면 자동으로 바뀜) |
| `config.yaml` | 연구 배경, 모델, 메일 주소 등 기본 설정 |
| `site/index.html` | 홈페이지 화면 (논문 보기 + 주제 편집) |
| `site/data/` | 날짜별 추천 기록. 매일 자동으로 쌓임 |
| `.github/workflows/digest.yml` | 매일 아침 실행 |
| `.github/workflows/topics.yml` | 주제 변경 이슈가 열리면 `topics.yaml`을 고치고 이슈를 닫음 |
| `.github/workflows/publish.yml` | 홈페이지 저장소로 파일을 복사 |

## 처음 설정 (이미 메일을 받고 있다면 4번부터)

### 1. GitHub 저장소 만들기

GitHub에 로그인 → 오른쪽 위 **+** → **New repository**. 이름은 `paper-digest` 정도로 하고 **Private**를 선택하세요.

### 2. 파일 올리기

**Add file → Upload files**로 `paper_digest.py`, `topics.py`, `topics.yaml`, `config.yaml`, `requirements.txt`, `README.md`, `.gitignore`, 그리고 `site` 폴더를 올립니다.

`.github`처럼 점으로 시작하는 폴더는 드래그할 때 빠지기 쉬워서, 워크플로 세 개는 따로 만드세요. **Add file → Create new file**을 누르고 파일 이름 칸에 `.github/workflows/digest.yml`을 그대로 입력한 다음 내용을 붙여넣고 **Commit changes**. `publish.yml`, `topics.yml`도 같은 방법으로 만듭니다.

### 3. 비밀값 등록

저장소 **Settings → Secrets and variables → Actions → New repository secret**:

| 이름 | 값 |
| --- | --- |
| `ANTHROPIC_API_KEY` | Claude Console(https://platform.claude.com)에서 발급한 API 키 |
| `SMTP_USER` | 보내는 Gmail 주소 |
| `SMTP_PASSWORD` | Gmail 앱 비밀번호 16자리 (https://myaccount.google.com/apppasswords) |
| `HOMEPAGE_TOKEN` | 홈페이지 저장소에 쓸 수 있는 토큰 (6번에서 만듦) |

### 4. config.yaml 확인

- `research_profile`: 이제 모든 주제에 공통으로 쓰는 **연구 배경**이에요. 주제별 관심사는 `topics.yaml`의 `description`에 적으니, 여기는 짧게 적으면 됩니다. 예:
  ```yaml
  research_profile: |
    I am an experimental condensed matter physicist working on quantum materials:
    time-resolved ARPES, MBE growth and cavity quantum engineering. I also follow LLM research.
  ```
- `email`: 보내는/받는 주소
- `arxiv` 항목 중 `categories`, `keywords`, `keyword_prefilter`, `max_candidates`는 이제 쓰지 않아요(주제마다 `topics.yaml`에서 정함). `categories`는 카테고리를 비워 둔 주제의 기본값으로만 쓰입니다.
- 새 항목(선택): 주제마다 하루에 평가할 최대 논문 수
  ```yaml
  arxiv:
    max_candidates_per_topic: 150
  ```

### 5. topics.yaml 확인

ARPES, Cavity quantum engineering, LLM and AI 세 주제가 들어 있어요. 6번까지 마치면 홈페이지에서 고칠 수 있고, 그 전에는 GitHub에서 파일을 직접 고쳐도 됩니다.

### 6. 홈페이지 연결 (GitHub Pages)

API는 이 저장소(`paper-digest`)에서만 써요. 여기서 추천과 요약을 만든 뒤, 결과 파일만 홈페이지 저장소 `<내 아이디>.github.io`로 복사합니다. 홈페이지 저장소에는 API 키도 워크플로도 필요 없어요.

홈페이지에는 두 곳에 올라가요.

| 위치 | 내용 |
| --- | --- |
| `_data/daily_papers.json` | Jekyll 홈페이지의 About 화면 "From the arXiv"와 arXiv picks 페이지가 읽는 데이터 (홈페이지 맨 위에 `_config.yml`이 있을 때만) |
| `papers/` | 주제별 보기, 한국어 번역, 날짜별 기록, 주제 편집 화면 (`https://<내 아이디>.github.io/papers/`) |

1. **홈페이지 저장소 구조 확인:** `_config.yml`, `_layouts`, `_includes`, `_data`가 저장소 **맨 위**에 있어야 해요. `website/` 같은 하위 폴더 안에 있으면 GitHub Pages가 사이트로 인식하지 못해요.
2. **Pages 켜기:** 홈페이지 저장소 **Settings → Pages**에서 Source를 **Deploy from a branch**, Branch를 **main / (root)** 로 두고 저장.
3. **토큰 만들기:** https://github.com/settings/personal-access-tokens/new
   - Repository access: **Only select repositories** → `<내 아이디>.github.io`만 선택
   - Permissions → Repository permissions → **Contents: Read and write**
   - 만든 토큰을 이 저장소(`paper-digest`)의 비밀값 `HOMEPAGE_TOKEN`으로 등록. 이미 `SITE_TOKEN`이라는 이름으로 등록해 뒀다면 그대로 써도 돼요.
   - 토큰이 만료되면 홈페이지 업데이트만 멈추고 메일은 계속 와요. 새로 만들어 비밀값을 바꾸면 됩니다.
4. **한국어 번역 보이게 하기 (Jekyll 홈페이지):** 압축 파일의 `homepage-updates/` 안에 있는 두 파일로 홈페이지 저장소의 같은 이름 파일을 바꾸세요. `_includes/paper-list.html`은 영어 요약 밑에 한국어 번역과 주제 이름을 보여주고, `arxiv.html`은 `papers/` 페이지로 가는 링크를 더해요.
5. **바로 올려보기:** 이 저장소의 **Actions → Publish homepage → Run workflow**. 1~2분 뒤 `https://<내 아이디>.github.io/papers/`가 열리면 성공이에요. 추천 기록은 첫 추천 실행 뒤부터 보여요.

다른 저장소나 경로를 쓰려면 `config.yaml`에 추가하세요:

```yaml
homepage:
  repo: sehyunphy/sehyunphy.github.io   # GitHub Pages로 공개되는 저장소
  path: papers                         # 주제별 보기·편집 화면을 둘 폴더
  data_file: _data/daily_papers.json   # Jekyll 데이터 파일. 쓰지 않으려면 ""
  keep_days: 120                       # Jekyll 데이터에 남길 날짜 수
```

### 7. 테스트 실행

**Actions → Daily paper digest → Run workflow**. 몇 분 뒤 메일이 오고 홈페이지에 오늘 날짜가 생기면 성공입니다. 이후로는 평일 오전 9:07(시카고 시간)에 자동으로 실행됩니다.

## 주제와 키워드 바꾸기

세 가지 방법이 있고, 어느 쪽이든 **다음 실행부터** 반영됩니다.

- **홈페이지 Topics 탭:** 주제 추가·삭제, 키워드와 카테고리 수정 후 **Save to GitHub**. 내용이 채워진 GitHub 이슈 창이 새 탭에 열리면 **Create**를 누르세요. 몇십 초 뒤 `topics.yaml`이 바뀌고 이슈에 결과가 댓글로 달린 뒤 자동으로 닫혀요.
- **추천 키워드:** 메일의 **Add / 추가** 링크나 홈페이지 Papers 탭의 **Add** 버튼. 메일 링크는 바로 이슈 창을 열고, 홈페이지 버튼은 Topics 탭의 편집 내용에 넣어 두니 한 번에 저장하면 됩니다.
- **직접 수정:** GitHub에서 `topics.yaml`을 열고 연필 아이콘.

카테고리를 비워 두고 저장하면 Claude가 주제에 맞는 arXiv 카테고리를 골라 채워요. 이슈는 저장소 주인이 연 것만, 제목이 `[topics]`로 시작하는 것만 처리합니다.

## 알아두면 좋은 점

- **시간:** arXiv는 미국 동부 기준 일~목 저녁 8시(시카고 7시)에 새 논문을 공개해서, 월~금 아침에 새 논문이 있어요. GitHub 서버가 붐비면 실행이 몇 분~수십 분 늦어질 수 있어요.
- **논문 수:** 주제마다 7점 이상 중 최대 3편. 7점 이상이 2편이 안 되면 5점 이상 차순위로 채웁니다. 한 논문이 여러 주제에 걸리면 위쪽 주제에만 나와요. 모두 `config.yaml`의 `digest` 항목에서 바꿀 수 있어요.
- **키워드 필터:** 주제의 `prefilter`가 켜져 있으면(기본값) 제목이나 초록에 키워드가 들어간 논문만 평가해요. 비용이 적고 arXiv 요청도 적지만, 다른 표현을 쓴 논문은 놓칠 수 있어요. 홈페이지 Topics 탭의 체크박스로 끌 수 있어요.
- **기록:** 평가한 논문은 `seen.json`에(주제별로), 추천 결과는 `site/data/digests/날짜.json`에 저장되고 매번 저장소에 자동 커밋돼요. 같은 날 다시 실행하면 새로 고른 논문만 그날 기록에 더해져요.
- **실패하면:** arXiv가 모든 주제에서 응답하지 않거나, Claude가 논문을 하나도 평가하지 못하면(API 키 오류 등) 실행이 빨간 X로 끝나고 로그 마지막 줄에 이유가 나와요.

## 비용

- **GitHub Actions, GitHub Pages:** 무료. 비공개 저장소도 GitHub Free 월 기본 제공량 안에서 충분해요.
- **Claude API:** 주제 수만큼 평가와 요약을 하니 주제가 늘면 비례해서 늘어요. 키워드 필터를 켜 두면 하루 몇 센트 수준입니다. 단가는 https://platform.claude.com/docs/en/about-claude/pricing 참고.

## 로컬에서 테스트하고 싶을 때 (선택)

```bash
python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
cp env.example .env   # 값 채우기
./venv/bin/python paper_digest.py --dry-run   # 메일 대신 digest_preview.html, .json 생성
```
