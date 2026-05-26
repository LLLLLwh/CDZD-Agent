"""
llm_tool模块

该模块提供了通用的llm调用
将llm调用进行封装,在后续调用时只需调用call_llm即可

"""
import os
from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
load_dotenv()
from langchain_openai import ChatOpenAI

def call_llm(query: str,system_instruction: str) -> str:
    """
    通用LLM处理
    :param query:问题
    :param system_instruction:某个业务场景对应的提示词是什么
    :return:
    """
    #1.获取模型信息
    api_key = os.getenv("OPENAI_API_KEY")
    api_base = os.getenv("OPENAI_BASE_URL")


    if not api_base or not api_key:
        raise ValueError("请设置OPENAI_API_KEY和OPENAI_BASE_URL")
    #2.创建模型
    llm = ChatOpenAI(model_name="gpt-4o-mini",
                   temperature=0.7,
                   openai_api_key=api_key,
                   openai_api_base=api_base) 
    #3.创建提示词模板
    chat_prompt_template=ChatPromptTemplate.from_messages({
        ("system", "{system_instruction}"),
        ("human", "{query}")
    })

    #创造链
    chain = chat_prompt_template | llm

    return chain.invoke({"query": query, "system_instruction": system_instruction}).content

if __name__ == '__main__':
    print(call_llm("当下Agent工程师这个岗位在长沙的就业环境怎么样", "您是一位AI就业分析的市场专家，请客观回答用户询问的就业问题"))


