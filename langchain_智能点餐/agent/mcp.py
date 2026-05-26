"""
实现LangChain中各个工具的定义（定义三个工具、工具一：实现常规问题的对话回答 工具二：实现菜品查询问题对话 工具三：实现距离范围配送问题对话）
"""
import logging
from typing import Dict,Any,Optional
from langchain.tools import tool,ToolException
import os
from langchain_智能点餐.tools.llm_tool import call_llm
from langchain_智能点餐.tools.pinecone_tool import search_menu_items_with_id
from langchain_智能点餐.tools.amap_tool import check_delivery_range
from langchain_智能点餐.tools.amap_tool import PathInputModel

def load_prompt_template(prompt_file_name: str) -> str:
    """加载指定目录下的提示词"""
    try:
        # 获取当前文件的目录的根目录
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        # 构建提示词文件路径
        prompt_path = os.path.join(project_root, 'prompt', f'{prompt_file_name}.txt')

        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read().strip()
    except Exception as e:
        logging.error(f"加载{prompt_file_name}文件中的提示词异常:{e}")
        return "无法加载指定文件中的提示词，请直接提供帮助"

@tool
def general_inquiry(query: str) -> str:
    """
        常规问询工具

        处理用户的一般性问题，包括但不限于：
        - 餐厅介绍和服务信息
        - 营业时间和联系方式
        - 优惠活动和会员服务
        - 其他非菜品相关的咨询

        Args:
            query: 用户的问询内容
            context: 可选的上下文信息，用于提供更精准的回复

        Returns:
            str: 针对用户问询的智能回复

        Raises:
            ToolException: 当处理查询时发生错误
        """
    try:
        #1.加载常规问题的提示
        prompt_template = load_prompt_template("general_inquiry")
        #2.调用LLM
        llm_response =  call_llm(query, prompt_template)
        #3.返回结果
        return llm_response
    except ToolException as e:
        raise ToolException(f"常规问询工具处理查询时发生错误:{e}")

@tool
def menu_inquiry(query: str) -> Dict[str, Any]:
    """
    智能菜品咨询工具

    专门处理与菜品相关的所有查询，包括：
    - 菜品介绍和详细信息
    - 价格和营养信息
    - 菜品推荐和搭配建议
    - 过敏原和饮食限制相关问题
    - 菜品可用性和特色介绍

    该工具会自动通过语义搜索找到最相关的菜品信息，然后基于这些信息回答用户问题。

    Args:
        query: 用户关于菜品的具体问题

    Returns:
        Dict[str, Any]: 包含推荐建议和菜品ID的字典
        {
            "recommendation": "基于菜品信息的推荐建议",
            "menu_ids": ["菜品ID1", "菜品ID2"]
        }

    Raises:
        ToolException: 当处理菜品查询时发生错误
    """
    try:
        #1.加载菜品推进啊问题的提示词
        prompt_templat = load_prompt_template("menu_inquiry")
        #2.从向量数据库中提取匹配的菜品信息
        similar_result = search_menu_items_with_id(query)
        # 3.构建菜品的查询prompt
        if similar_result["contents"]:
            menu_context = "\n".join([f"- {content}" for content in similar_result["contents"]])
            full_query = f"当前提供的菜品信息：\n{menu_context}\n\n请基于以上菜品信息回答用户的问题:\n{query}."
        else:
            full_query = f"没有相关的菜品信息,请基于一般菜谱回答用户问题:\n{query}."

        #4.调用模型
        llm_response = call_llm(full_query, prompt_templat)

        #5.封装字典结果返回
        return {
            "recommendation": llm_response,
            "menu_ids": similar_result["ids"]
        }
    except Exception as e:
        raise  ToolException(f"智能菜品咨询工具处理查询时发生错误:{e}")


@tool
def delivery_check_tool(address: str, travel_mode: Optional[PathInputModel] = None) -> str:
    """
    配送范围检查工具

    检查指定地址是否在配送范围内，并提供距离信息。

    Args:
        address: 配送地址
        travel_mode: 距离计算方式 (1=步行距离, 2=骑行距离, 3=驾车距离)

    Returns:
        str: 配送检查结果的格式化信息

    Raises:
        ToolException: 当配送检查失败时
    """

    # 调用配送检查功能
    try:
        result = check_delivery_range(address, travel_mode)


        if result["status"] == "success":
            status_text = "✅ 可以配送" if result["in_range"] else "❌ 超出配送范围"

            response = f"""
        配送信息查询结果：

        配送地址：{result['formatted_address']}
        配送距离：{result['distance']}公里)
        配送状态：{status_text}
                    """.strip()

        else:
            response = f"❌ 配送查询失败：{result['message']}"

        return response
    except  Exception as e:
        raise ToolException(f"配送检查失败: {str(e)}")

if __name__ == '__main__':
    # result =general_inquiry.invoke("你好呀，你们最晚营业到几点呀")
    # print(result)

    # result2 = menu_inquiry.invoke("请你给我推荐川菜")
    # print(result2)

    result3 = delivery_check_tool.invoke({"address":"长沙理工大学金盆岭校区南苑学生公寓5栋"})
    # result3 = delivery_check_tool.invoke("长沙理工大学金盆岭校区南苑学生公寓5栋","2")

    print(result3)