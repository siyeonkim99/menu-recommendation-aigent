# 🍳 개인 맞춤형 요리 추천 Agent

지금의 기분·컨디션·환경을 바탕으로 **먹고 싶은 음식의 성격을 추론**하고,
사용자가 실제로 **보유한 식재료(food_db)** 로 만들 수 있는 메뉴를 추천해주는
LangChain 기반 Tool Calling Agent입니다.

메뉴가 정해지면 실제 레시피를 검색하고, 부족한 재료의 대체 방법을 알려주며,
따라 하기 쉬운 단계별 조리 계획까지 만들어 줍니다.

---

## ✨ 주요 기능

| 기능 | 설명 |
|---|---|
| 음식 욕구 추론 | "뭐 먹지?" 상태에서 환경·기분·신체 상태로 원하는 음식의 특성을 추론 |
| 식재료 DB 관리 | 재료 추가 / 사용 / 수량 설정 / 삭제를 대화만으로 반영 |
| 메뉴 추천 | 보유 재료 기반으로 가장 적합한 메뉴 1개를 추천 |
| 레시피 검색 | Tavily 웹 검색으로 실제 조리법 탐색 |
| 재료 대체 판단 | 없는 재료를 대체 / 생략 / 필수 구매로 분류 |
| 조리 계획 생성 | 불 세기·시간·완료 기준을 포함한 단계별 안내 |

---

## 🧠 동작 흐름

```
사용자 입력
   │
   ├─ (뭘 먹을지 모름)      → infer_food_craving        음식 욕구 추론
   ├─ (재료 샀다/썼다)       → update_food_db           식재료 DB 갱신
   │
   ▼
recommend_menu                                        메뉴 1개 결정
   │
   ├─ (레시피 필요)          → search_recipe            Tavily 검색
   ├─ (재료 부족)            → check_ingredient_substitution
   │
   ▼
create_cooking_plan                                   단계별 조리 안내
```

LLM이 상황에 맞는 Tool을 **직접 선택**하며, 한 번의 요청에서
Tool 호출은 최대 `MAX_TOOL_ROUNDS`(기본 4) 라운드까지만 허용됩니다.

---

## 📦 설치

### 1. 요구 사항

- Python 3.9 이상
- OpenAI API Key
- Tavily API Key (레시피 검색 기능 사용 시)

### 2. 가상환경 생성 및 패키지 설치

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

pip install langchain-openai langchain-core langchain-tavily python-dotenv
```

또는 `requirements.txt` 를 만들어 사용해도 됩니다.

```txt
langchain-openai
langchain-core
langchain-tavily
python-dotenv
```

```bash
pip install -r requirements.txt
```

### 3. 환경 변수 설정

프로젝트 루트에 `.env` 파일을 생성합니다.

```env
OPENAI_API_KEY=sk-...
TAVILY_API_KEY=tvly-...
```

> `OPENAI_API_KEY` 가 없으면 실행 시 `ValueError` 가 발생합니다.
> `TAVILY_API_KEY` 는 없어도 실행은 되지만 레시피 검색 기능이 비활성화됩니다.

---

## ▶️ 실행

```bash
python cooking_agent.py
```

종료하려면 `exit` 또는 `quit` 을 입력하세요.

---

## 💬 사용 예시

```
사용자: 배고픈데 오늘 너무 피곤하고 자극적인 게 먹고 싶어

🔧 Tool: infer_food_craving
🔧 Tool: recommend_menu

Agent:
김치볶음밥을 추천드려요.
피곤할 때는 짭짤하고 감칠맛 있는 음식이 잘 맞고,
지금 가지고 있는 김치·계란·양파만으로 10분 안에 만들 수 있어요.
...
```

```
사용자: 오늘 마트에서 대파 3개 샀어

🔧 Tool: update_food_db

Agent:
대파 3개를 재료 목록에 추가했어요.
```

```
사용자: 그거 어떻게 만드는지 알려줘

🔧 Tool: search_recipe
🔧 Tool: create_cooking_plan

Agent:
1단계. 팬을 중불로 달구고 기름을 두르세요...
```

---

## 🛠 Tool 상세

### 1. `infer_food_craving`
현재 환경, 기분, 신체 상태, 시간대를 받아
**맛 / 자극 정도 / 온도 / 식감 / 포만감 / 조리 의향**을 추론합니다.
이 단계에서는 구체적인 메뉴를 결정하지 않습니다.

### 2. `update_food_db`
메모리 기반 식재료 DB를 갱신합니다.

| operation | 설명 |
|---|---|
| `add` | 새로 구매한 재료 추가 (기존 수량에 더함) |
| `use` | 사용한 만큼 차감, 0 이하가 되면 자동 삭제 |
| `set` | 현재 수량을 지정 값으로 덮어쓰기 |
| `remove` | 해당 재료 완전 삭제 |

단위(unit)가 기존 저장값과 다르면 오류 메시지를 반환합니다.

### 3. `recommend_menu`
음식 욕구 + `food_db` 재료를 기준으로 메뉴를 **정확히 1개** 추천합니다.

추천 기준:
1. 한국인에게 익숙하고 자주 먹는 음식 우선
2. 호불호가 적은 음식 우선 (김치볶음밥, 된장찌개 등)
3. 배달로 팔릴 법한 조합이 안 나오면 두 개의 메뉴로 안내
   (예: 고등어 + 된장 → 고등어구이 & 된장찌개)
4. 돈 주고 사 먹을 만한 메뉴 위주

### 4. `search_recipe`
`TavilySearch`(max_results=3)로 실제 레시피를 검색합니다.
**메뉴가 확정된 뒤에만** 호출됩니다.

### 5. `check_ingredient_substitution`
각 재료를 `그대로 사용 / 대체 가능 / 생략 가능 / 반드시 추가 필요` 로 분류하고
대체 시 맛의 차이를 설명합니다.

### 6. `create_cooking_plan`
행동, 재료, 불 세기, 시간, 완료 기준을 포함한 단계별 조리 순서를 생성합니다.

---

## 🧩 구현 포인트

### 슬라이딩 윈도우 대화 기록

`MAX_HISTORY_TURNS = 4`

메시지 **개수**가 아니라 **`HumanMessage` 경계**를 기준으로 잘라냅니다.
Tool Calling 한 턴은 다음 메시지를 모두 포함할 수 있기 때문입니다.

```
HumanMessage → AIMessage(tool_calls) → ToolMessage → AIMessage
```

개수 기준으로 자르면 대응하는 `AIMessage` 없이 `ToolMessage` 만 남아
OpenAI 메시지 규칙이 깨집니다.

### Tool Round 초과 처리

`MAX_TOOL_ROUNDS` 를 초과하면 `tool_calls` 가 담긴 `AIMessage` 를
**history에 저장하지 않고** 종료합니다.
저장해버리면 다음 요청에서 "tool_calls에 대응하는 ToolMessage가 없다"는
오류가 발생하기 때문입니다.

---

## ⚠️ 알려진 제한 사항

- `food_db` 는 **메모리 기반**이라 프로그램을 재시작하면 초기값으로 돌아갑니다.
  영구 저장이 필요하면 JSON 파일이나 SQLite로 교체하세요.
- 대화 기록도 메모리에만 존재하며, 최근 4턴만 유지됩니다.
- Tool 함수들은 실제 로직 대신 **LLM에게 줄 지시문(프롬프트)을 반환**하는 구조입니다.
  실제 판단은 LLM이 수행합니다.
- 검색 결과의 레시피는 자동 검증되지 않으므로 참고용으로만 사용하세요.

---

## 🔧 설정 값

| 변수 | 기본값 | 설명 |
|---|---|---|
| `model` | `gpt-4.1-mini` | 사용 LLM 모델 |
| `temperature` | `0.2` | 응답 일관성 |
| `MAX_HISTORY_TURNS` | `4` | 유지할 대화 턴 수 |
| `MAX_TOOL_ROUNDS` | `4` | 요청당 최대 Tool 호출 라운드 |
| `max_results` (Tavily) | `3` | 레시피 검색 결과 수 |

---

## 📁 프로젝트 구조

```
.
├── cooking_agent.py     # 전체 Agent 코드
├── .env                 # API Key (git에 커밋하지 말 것)
├── requirements.txt
└── README.md
```

> `.env` 는 반드시 `.gitignore` 에 추가하세요.