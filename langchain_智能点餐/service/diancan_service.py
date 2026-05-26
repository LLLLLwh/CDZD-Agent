"""
智能点餐助手 服务类封装

封装三个核心功能：
- smart_chat: 调用 assistant.py 中的 chat_with_assistant 函数
- delivery_check: 调用 check_delivery_range 函数 获取配送范围展示
- get_menu: 调用 get_menu_items 函数 获取菜品区域数据的展示
"""
from langchain_智能点餐 .tools.amap_tool import PathInputModel


def get_menu():
    """获取菜品区域数据的展示"""
    from langchain_智能点餐.tools.db_tool import get_menu_items
    return get_menu_items()

def check_delivery_range(adress:str,model:PathInputModel):
    """获取配送范围的展示"""
    from langchain_智能点餐.tools.amap_tool import check_delivery_range
    return check_delivery_range(adress,model)


def smart_chat(user_query: str):
    """对话接口"""
    from langchain_智能点餐.agent.assistant import chat_with_assistant
    return chat_with_assistant(user_query)