"""
智能点餐助手主程序
LangChain中Agent组件的作用:根据自然语言选择工具，调用工具。
该程序构建了一个包含工具选择功能的LLM系统(相当于LangChain中的Agent角色)，能够：
1. 自动选择合适的工具（常规咨询、菜品推荐、配送范围检查）
2. 调用相应工具并返回结果
3. 提供自然、友好的对话体验
"""
import logging
import time
from json import JSONDecodeError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
from typing import Dict, Any
from langchain_智能点餐.tools.llm_tool import call_llm
import json
from langchain_智能点餐.agent.mcp import general_inquiry,menu_inquiry,delivery_check_tool

class SmartRestaurantAssistant:
    """智慧点餐小助手类,模仿creat_agent,手搓agent"""
    def __init__(self):
        """构造函数 初始化小助手需要的参数"""
        self.tools={
            "general_inquiry":general_inquiry,
            "menu_inquiry":menu_inquiry,
            "delivery_check_tool":delivery_check_tool

        }
        self.instruction="""你是一个智能餐厅助手的意图分析器。
        请分析用户问题意图，并且选择最合适的工具来处理：

        工具说明：
        1. general_inquiry: 处理餐厅常规咨询（营业时间、地址、电话、优惠活动、预约等）
        2. menu_inquiry: 处理智能菜品推荐和咨询（推荐菜品、介绍菜品、询问菜品信息、点餐等）
        3. delivery_check_tool: 处理配送范围检查（查询某个地址是否在配送范围内、能否送达等）

        你必须严格按照以下JSON格式返回，不要包含任何其他文字：
        {
            "tool_name": "工具名称",
             "format_query": "处理后的用户问题"
        }

        正确示例：
        用户："你们几点营业？" -> {"tool_name": "general_inquiry", "format_query": "营业时间"}
        用户："推荐川菜系列的菜品" -> {"tool_name": "menu_inquiry", "format_query": "推荐川菜"}
        用户："能送到武汉大学吗？" -> {"tool_name": "delivery_check_tool", "format_query": "武汉大学"}

        重要规则：
        - 只返回纯JSON，不要有任何额外字符和解释
        - 确保JSON格式完全正确
        - tool_name必须是以下之一：general_inquiry, menu_inquiry, delivery_check_tool
        - format_query要简洁明了地概括用户问题

        记住：如果你错误的选择工具，你会受到惩罚，并且系统将会出现崩溃。
        """

        self.max_retries = 3 #最大重试次数
        self.backoff=1 #重试延迟时间
    #兜底机制
    def _fallback_intent_analysis(self, uses_query: str) -> Dict[str, str]:
        """兜底意图分析"""
        logger.info("使用兜底意图分析")
        # 配送相关关键词
        delivery_keywords = ["配送", "送达", "送到", "送货", "外卖", "地址", "区域", "范围"]
        # 菜单相关关键词
        menu_keywords = ["菜单", "菜品", "推荐", "点餐", "招牌", "特色", "什么好吃", "有什么菜"]
        # 常规咨询关键词
        general_keywords = ["营业", "时间", "电话", "预约", "预订", "位置", "在哪", "多少钱", "优惠", "活动"]
        # 检查配送意图
        if any(keyword in uses_query for keyword in delivery_keywords):

            return {"tool_name": "delivery_check_tool", "format_query": uses_query}

        # 检查菜单意图
        elif any(keyword in uses_query for keyword in menu_keywords):
            return {"tool_name": "menu_inquiry", "format_query": uses_query}

        # 默认常规咨询
        else:
            return {"tool_name": "general_inquiry", "format_query": uses_query}


    def _analyze_intention(self,user_query: str,last_error: str | None = None) -> Dict[str, Any]:
        try:
            """意图分析"""
            #判断是否传入错误信息
            instruction = self.instruction
            if last_error:
                instruction += f"\n\n上次解析失败，错误信息：{last_error}\n请根据错误信息修正JSON格式，确保返回正确的JSON。"
            #调用大模型
            response_str = call_llm(user_query,instruction) #会返回json字符串‘{“tool_name”:"dsadsa","format_query":"sdsadas"}’
            #防止大模型生成markdowm形式的json
            if response_str.startswith("```json"):
                response_str = response_str[7:]
            if response_str.endswith("```"):
                response_str = response_str[:-3]
            llm_response_dict = json.loads(response_str)#将json字符串转换成字典
            #检查字典结构是否是想要的
            if not all(key in llm_response_dict for key in ["tool_name", "format_query"]):
                raise ValueError(f"无效的工具结构信息: {llm_response_dict}")
            #检查工具名称
            if llm_response_dict['tool_name'] not in self.tools:
                raise ValueError(f"无效的工具结构信息: {llm_response_dict}")
            return llm_response_dict
        except Exception as e:
            logger.warning(f"JSON解析失败: {e}")
            raise e  # 将异常抛给上层处理重试

    def analyse_intent_with_retry(self, query: str) -> Dict[str, str]:
        logger.info(f"分析用户意图: {query}")

        last_error = None
        for retry in range(self.max_retries):#[0,1,2]
            try:
                logger.info(f"意图分析第 {retry + 1} 次尝试")
                llm_response_dict = self._analyze_intention(query, last_error)
                logger.info(f"意图分析成功: {llm_response_dict}")
                return llm_response_dict
            except(JSONDecodeError, ValueError) as e:
                last_error = str(e)
                logger.warning(f"第 {retry + 1} 次尝试失败: {last_error}")

                if retry < self.max_retries - 1:
                    time.sleep(self.backoff)
        logger.error(f"重试的次数已经达到了最大{self.max_retries},将启动兜底机制")
        return self._fallback_intent_analysis(query)



    def execute_tool(self,tool_name: str,query: str) -> Dict[str, Any] | str:
        try:
            """执行工具"""
            # 检查工具名称
            if tool_name not in self.tools:
                raise ValueError(f"无效的工具名称:{tool_name}")
            # 执行工具
            #常规问题工具
            if tool_name == "general_inquiry":
                tool_result = self.tools[tool_name].invoke({"query": query})
            elif tool_name == "menu_inquiry":
                tool_result = self.tools[tool_name].invoke({"query": query})
            else:
                tool_result = self.tools[tool_name].invoke({"address": query,"travel_mode": "2"})#默认骑电动车规划，"travel_mode": "2"可不写

            return tool_result
        except Exception:
            raise Exception("工具执行错误")

    def invoke(self,user_query: str):
        """和小助手聊天"""
        #1.分析用户意图
        structured_tool = self.analyse_intent_with_retry(user_query)
        #1.1获取工具名
        tool_name = structured_tool["tool_name"]
        #1.2获取处理后的用户问题
        query = structured_tool["format_query"]
        #2.执行工具
        tool_response = self.execute_tool(tool_name,query)
        #3.返回结果
        return tool_response





#定义全局方法（给service调用）
def chat_with_assistant(user_query: str):
    #实例化小助手
    assistant=SmartRestaurantAssistant()
    #调用小助手
    assistant_response =  assistant.invoke(user_query)
    print(f"小助手的回复：\n{assistant_response}")
    #返回结果
    return assistant_response


if __name__ == '__main__':
    chat_with_assistant("湖南省长沙市雨花区凯德广场")