
# ============================================================
# 0. 라이브러리 불러오기
# ============================================================

import os
from typing import Optional

from dotenv import load_dotenv

from langchain_openai import ChatOpenAI

from langchain_core.tools import tool

from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
    ToolMessage,
)
from langchain_tavily import TavilySearch

# ============================================================
# 1. 환경 변수 설정
# ============================================================

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")


if not OPENAI_API_KEY:
    raise ValueError(
        "OPENAI_API_KEY가 설정되지 않았습니다."
    )


# ============================================================
# 2. LLM
# ============================================================

llm = ChatOpenAI(
    model="gpt-4.1-mini",
    temperature=0.2,
)


# ============================================================
# 3. 슬라이딩 윈도우 대화 기록
# ============================================================

# 최근 메시지만 유지한다.
#
# Tool Calling 과정에서도
#
# HumanMessage
# AIMessage
# ToolMessage
#
# 가 모두 포함될 수 있기 때문에
# 너무 크게 설정하지 않는다.

MAX_HISTORY_TURNS = 4

chat_history = []


def trim_chat_history():
    """
    Tool Calling 메시지 구조를 깨뜨리지 않도록
    최근 N개의 사용자 대화 턴 전체를 유지한다.

    한 턴은 다음과 같은 메시지를 모두 포함할 수 있다.

    HumanMessage
    -> AIMessage(tool_calls=...)
    -> ToolMessage
    -> AIMessage

    메시지 개수 기준으로 자르면 ToolMessage가
    대응하는 AIMessage 없이 남을 수 있으므로
    반드시 HumanMessage 경계를 기준으로 자른다.
    """

    human_indexes = [
        i
        for i, message in enumerate(chat_history)
        if isinstance(message, HumanMessage)
    ]

    if len(human_indexes) <= MAX_HISTORY_TURNS:
        return

    start_index = human_indexes[-MAX_HISTORY_TURNS]
    del chat_history[:start_index]


def add_to_history(message):
    """
    Chat History에 메시지를 추가하고
    최근 N개의 완전한 대화 턴만 유지한다.
    """

    chat_history.append(message)
    trim_chat_history()


# ============================================================
# 4. 메모리 기반 식재료 DB
# ============================================================

# 실습용 식재료 DB이다. 프로그램을 다시 실행하면 초기값으로 재설정된다.
food_db = {
    "계란": {"quantity": 6, "unit": "개"},
    "양파": {"quantity": 2, "unit": "개"},
    "김치": {"quantity": 300, "unit": "g"},
}


# ============================================================
# 5. Tool 1 - 음식 욕구 추론
# ============================================================

@tool
def infer_food_craving(
    current_environment: str,
    mood: Optional[str] = None,
    physical_state: Optional[str] = None,
    time_context: Optional[str] = None,
) -> str:
    """
    현재 환경과 상태를 바탕으로 원하는 음식의 특성을 추론한다.
    구체적인 메뉴는 결정하지 않는다.
    """

    return f"""
[음식 욕구]

환경:
{current_environment}

기분:
{mood}

신체 상태:
{physical_state}

시간:
{time_context}

다음 음식 특성을 추론한다.

- 맛
- 자극 정도
- 온도
- 식감
- 포만감
- 조리 의향
- 추론 근거

구체적인 메뉴는 결정하지 않는다.
"""


# ============================================================
# 6. Tool 2 - 식재료 DB 업데이트
# ============================================================

@tool
def update_food_db(
    operation: str,
    ingredient_name: str,
    quantity: float = 0,
    unit: str = "",
) -> str:
    """
    사용자의 메모리 기반 식재료 DB를 업데이트한다.

    operation:
    - add: 새로 구매한 재료를 추가한다.
    - use: 요리에 사용한 만큼 재료 수량을 감소시킨다.
    - set: 현재 재료 수량을 지정한 값으로 설정한다.
    - remove: 해당 재료를 완전히 삭제한다.
    """

    ingredient_name = ingredient_name.strip()

    if operation == "add":
        if ingredient_name not in food_db:
            food_db[ingredient_name] = {"quantity": 0, "unit": unit}
        elif unit and food_db[ingredient_name]["unit"] != unit:
            return (
                f"{ingredient_name}의 단위가 일치하지 않습니다: "
                f"저장된 단위는 {food_db[ingredient_name]['unit']}이고, "
                f"입력된 단위는 {unit}입니다."
            )

        food_db[ingredient_name]["quantity"] += quantity
        if not food_db[ingredient_name]["unit"]:
            food_db[ingredient_name]["unit"] = unit

    elif operation == "use":
        if ingredient_name not in food_db:
            return f"{ingredient_name}은(는) 현재 food_db에 없습니다."

        if unit and food_db[ingredient_name]["unit"] != unit:
            return (
                f"{ingredient_name}의 단위가 일치하지 않습니다: "
                f"저장된 단위는 {food_db[ingredient_name]['unit']}이고, "
                f"입력된 단위는 {unit}입니다."
            )

        food_db[ingredient_name]["quantity"] -= quantity

        if food_db[ingredient_name]["quantity"] <= 0:
            del food_db[ingredient_name]
            return (
                f"{ingredient_name}을(를) 모두 사용하여 food_db에서 삭제했습니다.\n\n"
                f"현재 food_db: {food_db}"
            )

    elif operation == "set":
        food_db[ingredient_name] = {"quantity": quantity, "unit": unit}

    elif operation == "remove":
        if ingredient_name in food_db:
            del food_db[ingredient_name]
        return f"{ingredient_name}을(를) 삭제했습니다.\n\n현재 food_db: {food_db}"

    else:
        return "잘못된 operation입니다. add, use, set, remove 중 하나를 사용하세요."

    return f"food_db를 업데이트했습니다.\n\n현재 food_db: {food_db}"


# ============================================================
# 7. Tool 3 - 메뉴 추천
# ============================================================

@tool
def recommend_menu(
    craving_profile: str,
    cooking_environment: str,
    available_time: Optional[str] = None,
    avoid_ingredients: Optional[str] = None,
) -> str:
    """
    추론된 음식 욕구와 현재 food_db에 저장된 식재료를 이용하여
    만들 수 있는 메뉴 1개를 추천한다.
    """

    if not food_db:
        return (
            "[메뉴 추천 불가]\n\n"
            "food_db가 비어 있습니다. 먼저 보유 식재료를 등록해주세요."
        )

    return f"""
            [메뉴 추천]

            음식 욕구:
            {craving_profile}

            현재 food_db:
            {food_db}

            조리 환경:
            {cooking_environment}

            가능한 조리 시간:
            {available_time}

            피해야 할 재료:
            {avoid_ingredients}

            가장 적합한 메뉴를 정확히 1개 추천한다.

            추천 우선순위:
            1. 사용자의 음식 욕구와 잘 맞는가?
            2. food_db에 이미 있는 재료를 최대한 활용할 수 있는가?
            3. 부족한 재료를 최소화할 수 있는가?
            4. 현재 조리 환경에서 만들 수 있는가?
            5. 사용 가능한 조리 시간 안에 만들 수 있는가?
            6. 피해야 할 재료를 제외했는가?

            중요:
            - food_db에 없는 재료를 사용자가 가지고 있다고 가정하지 않는다.
            - 가능하면 food_db의 재료만으로 만들 수 있는 메뉴를 우선한다.
            - 필요한 재료가 부족하다면 명확하게 표시한다.
            - 이 단계에서는 레시피를 검색하지 않는다.

            [메뉴 추천 기준]
            1. 한국 사람들이 자주 즐겨먹거나, 많이 접해본 음식을 우선적으로 추천한다.

            2. 사용자의 취향을 안타고, 호불호가 없는 음식을 우선적으로 추천한다. (예: 김치볶음밥, 된장찌개, 계란후라이 등)

            3. 만약 주어진 재료로 메뉴를 추천하는 과정에서 실제 배달로 판매가 될 법한 메뉴선정을 못했다면, 메뉴를 두개의 메뉴로 안내한다. (예: [고등어와 된장이 주워진 경우] 고등어 구이와 된장찌개.)

            4. 사람들이 돈주고 사먹거나 시켜먹을 만한 메뉴를 추천한다.


            출력:
            - 메뉴 이름
            - 음식 욕구와 잘 맞는 이유
            - food_db에서 사용할 재료
            - 부족한 재료
            - 대체 가능한 재료
            - 예상 조리 시간
"""


# ============================================================
# 8. Tool 4 - Tavily 레시피 검색
# ============================================================

@tool
def search_recipe(menu_name: str) -> str:
    """
    결정된 메뉴의 실제 레시피를 TavilySearch를 이용해 검색한다.
    메뉴 추천 단계에서는 사용하지 않는다.
    """

    if not TAVILY_API_KEY:
        return "TAVILY_API_KEY가 없습니다."

    try:

        tavily_search = TavilySearch(
            max_results=3,
            topic="general",
            search_depth="basic",
        )

        result = tavily_search.invoke(
            {
                "query": f"{menu_name} 레시피 조리법"
            }
        )

        return str(result)

    except Exception as e:

        return f"Tavily 검색 오류: {e}"
# ============================================================
# 9. Tool 5 - 재료 대체
# ============================================================

@tool
def check_ingredient_substitution(
    recipe_ingredients: str,
    user_ingredients: str,
) -> str:
    """
    레시피 재료와 보유 재료를 비교하여 대체 및 생략 가능성을 판단한다.
    """

    return f"""
[재료 대체]

레시피 재료:
{recipe_ingredients}

보유 재료:
{user_ingredients}

각 재료를 다음 중 하나로 판단한다.

1. 그대로 사용
2. 대체 가능
3. 생략 가능
4. 반드시 추가 필요

대체 시 맛의 차이도 간단히 설명한다.
"""


# ============================================================
# 10. Tool 6 - 조리 계획
# ============================================================

@tool
def create_cooking_plan(
    menu_name: str,
    recipe_information: str,
    available_ingredients: str,
    cooking_environment: str,
) -> str:
    """
    결정된 메뉴를 실제로 따라 할 수 있는 조리 순서로 만든다.
    """

    return f"""
[조리 계획]

메뉴:
{menu_name}

레시피:
{recipe_information}

보유 재료:
{available_ingredients}

조리 환경:
{cooking_environment}

사용자가 바로 따라 할 수 있도록
간단한 단계별 조리 순서를 작성한다.

각 단계에는 가능하면
행동, 재료, 불 세기, 시간, 완료 기준을 포함한다.
"""


# ============================================================
# 11. Tool 등록
# ============================================================

tools = [
    infer_food_craving,
    update_food_db,
    recommend_menu,
    search_recipe,
    check_ingredient_substitution,
    create_cooking_plan,
]


# ============================================================
# 12. Tool을 LLM에 연결
# ============================================================

llm_with_tools = llm.bind_tools(tools)


# Tool 이름으로 실제 함수를 찾는다.

tool_map = {
    tool.name: tool
    for tool in tools
}


# ============================================================
# 13. 시스템 프롬프트
# ============================================================

SYSTEM_PROMPT = """
너는 개인화 요리 추천 AI다.

목표:
사용자가 지금 먹고 싶은 것을 파악하고
food_db에 저장된 현재 재료로 실제 만들 수 있는 메뉴를 추천한다.

대화 순서:

1. 사용자가 무엇을 먹을지 모르면
   현재 환경, 기분, 신체 상태를 이용해 음식 욕구를 추론한다.

2. 사용자가 재료를 새로 샀거나 사용했다고 말하면 update_food_db로 food_db를 갱신한다.

3. 음식 욕구가 정해지면 food_db의 현재 재료와 함께 recommend_menu를 사용하여 메뉴를 결정한다.

4. 메뉴가 결정되고 실제 레시피가 필요할 때만
   search_recipe를 사용한다.

5. 재료가 부족할 경우에만
   check_ingredient_substitution을 사용한다.

6. 사용자가 실제 요리를 시작할 때
   create_cooking_plan을 사용한다.

중요:

- 이미 알고 있는 정보는 다시 질문하지 않는다.
- 한 사용자 입력에서 필요한 Tool만 사용한다.
- 필요한 경우 Tool을 순차적으로 호출할 수 있지만 불필요한 Tool 호출은 피한다.
- 메뉴 추천을 위해 레시피 검색을 먼저 하지 않는다.
- 가장 적합한 메뉴 1개를 우선 추천한다.
- food_db에 없는 재료를 가지고 있다고 가정하지 않는다.
- 재료 구매/사용 정보는 대화 기억에만 두지 말고 update_food_db로 반영한다.
- 사용자가 요리 중이면 한 번에 한 단계씩 안내한다.
"""


# ============================================================
# 14. Tool 실행
# ============================================================

def execute_tool(tool_call):
    """
    LLM이 요청한 Tool 하나를 실행한다.
    """

    tool_name = tool_call["name"]
    tool_args = tool_call["args"]

    print(
        f"\n🔧 Tool: {tool_name}"
    )

    selected_tool = tool_map.get(tool_name)

    if selected_tool is None:

        return (
            f"알 수 없는 Tool입니다: {tool_name}"
        )

    try:

        result = selected_tool.invoke(
            tool_args
        )

        return str(result)

    except Exception as e:

        return (
            f"Tool 실행 오류: {e}"
        )


# ============================================================
# 15. Agent
# ============================================================

def run_agent(user_input: str):
    """
    한 번의 사용자 입력을 처리한다.

    Tool Calling을 최대 MAX_TOOL_ROUNDS번까지만 허용한다.

    예:
        사용자 입력
        → LLM
        → infer_food_craving
        → LLM
        → recommend_menu
        → LLM 최종 답변

    또는:

        사용자 입력
        → LLM
        → update_food_db 여러 개
        → LLM 최종 답변

    중요한 점:
    AIMessage에 tool_calls가 존재하면
    반드시 모든 tool_call_id에 대응하는 ToolMessage를 만든 뒤
    다음 LLM 호출로 넘어간다.
    """

    # ========================================================
    # 1. 사용자 메시지 저장
    # ========================================================

    user_message = HumanMessage(
        content=user_input
    )

    add_to_history(
        user_message
    )


    # ========================================================
    # 2. Tool 호출 최대 반복 횟수
    # ========================================================

    MAX_TOOL_ROUNDS = 4


    # ========================================================
    # 3. Controlled Tool Calling Loop
    # ========================================================

    for round_index in range(MAX_TOOL_ROUNDS + 1):

        messages = [
            SystemMessage(
                content=SYSTEM_PROMPT
            )
        ]

        messages.extend(
            chat_history
        )


        # ----------------------------------------------------
        # LLM 호출
        # ----------------------------------------------------

        response = llm_with_tools.invoke(
            messages
        )


        # ----------------------------------------------------
        # Tool 호출이 없는 경우 = 최종 자연어 응답
        # ----------------------------------------------------

        if not response.tool_calls:

            add_to_history(
                response
            )

            return response.content


        # ----------------------------------------------------
        # 최대 Tool Round를 넘긴 경우
        #
        # 중요:
        # tool_calls가 들어 있는 AIMessage를 history에 저장한 채
        # 종료하면 다음 요청에서 OpenAI 메시지 규칙이 깨진다.
        #
        # 따라서 이 경우 response를 history에 저장하지 않는다.
        # ----------------------------------------------------

        if round_index >= MAX_TOOL_ROUNDS:

            return (
                "한 번의 요청에서 허용된 Tool 호출 횟수를 초과했습니다.\n"
                "현재까지 처리된 내용을 기준으로 다시 요청해주세요."
            )


        # ----------------------------------------------------
        # AI의 Tool Call 메시지 저장
        #
        # 반드시 이 메시지 다음에 모든 ToolMessage가 와야 한다.
        # ----------------------------------------------------

        add_to_history(
            response
        )


        # ----------------------------------------------------
        # 이번 AIMessage가 요청한 모든 Tool 실행
        # ----------------------------------------------------

        for tool_call in response.tool_calls:

            tool_result = execute_tool(
                tool_call
            )

            tool_message = ToolMessage(
                content=tool_result,
                tool_call_id=tool_call["id"],
            )

            add_to_history(
                tool_message
            )


    return "요청을 처리하지 못했습니다."


# ============================================================
# 16. CLI
# ============================================================

def main():

    print("=" * 60)
    print("🍳 개인 맞춤형 요리 추천 Agent")
    print("=" * 60)

    print(
        "\n배고픈데 뭘 먹을지 모르겠다면 이야기해주세요."
    )

    print(
        "예:"
    )

    print(
        "배고픈데 오늘 너무 피곤하고 "
        "자극적인 게 먹고 싶어."
    )

    print(
        "\n종료: exit / quit"
    )

    print(
        f"현재 슬라이딩 윈도우: "
        f"최근 {MAX_HISTORY_TURNS}개 대화 턴"
    )

    print()


    while True:

        user_input = input(
            "사용자: "
        ).strip()


        # ----------------------------------------------------
        # 종료
        # ----------------------------------------------------

        if user_input.lower() in [
            "exit",
            "quit",
        ]:

            print(
                "\nCooking Agent를 종료합니다."
            )

            break


        # ----------------------------------------------------
        # 빈 입력
        # ----------------------------------------------------

        if not user_input:
            continue


        # ----------------------------------------------------
        # Agent 실행
        # ----------------------------------------------------

        try:

            response = run_agent(
                user_input
            )

            print(
                "\nAgent:"
            )

            print(
                response
            )

            print()

        except Exception as e:

            print(
                f"\n오류가 발생했습니다: {e}\n"
            )


# ============================================================
# 17. 프로그램 시작
# ============================================================

if __name__ == "__main__":
    main()
