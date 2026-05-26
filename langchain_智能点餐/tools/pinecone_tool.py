"""
Pinecone向量数据库工具模块

该模块提供Pinecone向量数据库的连接和操作功能，
用于存储和查询菜品信息的向量化数据，支持语义搜索
自我总结：首先创建了PineconeVertorDB类，在这个类内定义几个方法，第一个initialize_connection是初始化pinecone中的客户端对象以及索引对象，第二个clear_index_vectors清楚索引对象所指定的向量空间中的向量
        第三个upsert_menu_data则是将文本向量存储到PineCone向量数据库，执行的写操作，
        值得注意的都是_ebedding_content、_validate_datasource、_splite_content是upsert_menu_data的三个内部方法，分别执行的功能是：将文本内容转化为向量、验证数据源是否存在以及分割文本成为文本块
        第四个search_similar_menu_item则是语义搜索
        pinecone_input是把upsert_menu_data封装的全局函数，以供其他模块直接调用
        search_menu_items和search_menu_items_with_id是把search_similar_menu_item封装的全局函数，以便其他模块直接调用，其中search_menu_items_with_id是面向前端展示的

"""
import pinecone
from pinecone import Pinecone, ServerlessSpec
import os
from dotenv import load_dotenv
import dashscope
from typing import List, Dict, Any
load_dotenv()
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
import re

class PineconeVertorDB:
    """
    Pinecone向量数据库工具类
    """
    def __init__(self):
        self.pinecone_api_key = os.getenv("PINECONE_API_KEY")
        self.dashscope_api_key = os.getenv("DASHSCOPE_API_KEY")
        self.pinecone_env = os.getenv("PINECONE_ENV")

        #配置索引名字、嵌入模型名字、嵌入模型的维度
        self.index_name = "menu-item-index"
        self.embedding_model = "text-embedding-v4"
        self.dimension = 1536
        #配置pinecone客户端对象以及索引对象
        self.pc = None
        self.index = None

    def initialize_connection(self) -> bool:
        """初始化pinecone向量数据库的客户端对象以及索引对象"""
        try:
            #1.判断pinecone_api_key
            if not self.pinecone_api_key:
                logger.error("请配置PINECONE_API_KEY环境变量")
                return False
            #2.初始化pinecone客户端对象
            self.pc = Pinecone(api_key=self.pinecone_api_key)
            #3.初始化索引对象
            if not self.pc.has_index(self.index_name):##官网API文档写了
                self.pc.create_index(
                    name = self.index_name,
                    vector_type = "dense",
                    metric = "cosine",
                    dimension = self.dimension,
                    spec=ServerlessSpec(
                        cloud="aws",
                        region=self.pinecone_env
                    )
                )
            self.index = self.pc.Index(self.index_name)
            logger.info("初始化pinecone向量数据库的索引对象成功")
            return  True
        except Exception as e:
            logger.error(f"初始化pinecone向量数据库的客户端对象以及索引对象失败: {e}")
            return False

    def clear_index_vectors(self) -> bool:

        """清空索引中的向量数据"""
        try:
            if not self.index and not self.initialize_connection():
                logger.error("索引不存在或者请先初始化pinecone向量数据库的索引对象")
                return False
            vector_status = self.index.describe_index_status()#获取索引状态
            count = vector_status["total_vector_count"]#获取向量数量

            if count == 0:
                logger.info("索引中已经没有向量数据")
                return True
            self.index.delete(delete_all=True)
            logger.info(f"成功清空索引中的向量数据")
            return True
        except Exception as e:
            logger.error(f"清空索引中的向量数据失败: {e}")
            return False

    def _ebedding_content(self, content: str) ->List[float] or None:
        """
        向量嵌入内容
        :param content: 内容
        :return: 向量
        """
        try:
            #1.判断dashscope_api_key
            if not self.dashscope_api_key:
                logger.error("请配置DASHSCOPE_API_KEY环境变量")
                return None
            #2.发送请求
            resp = dashscope.TextEmbedding.call(
                api_key=self.dashscope_api_key,
                model=self.embedding_model,
                input=content,
                # 将向量维度设置为 256
                dimension=self.dimension
            )
            #3.解析响应结果，提取向量列表值
            if resp.status_code == 200:
                logger.info("发送文本嵌入模型请求处理成功")
                return resp.get("output").get("embeddings")[0].get("embedding")
            else:
                logger.error(f"发送文本嵌入模型请求处理失败: {resp.status_code}")
                return None

        except Exception as e:
            logger.error(f"发送文本嵌入模型请求处理失败: {e}")
            return None

    def _validate_datasource(self,validata_content:str) -> bool:
        """
        数据源校验
        :param validata_content: 待校验内容
        :return:
        """
        #1.判断数据源是否存在
        if not validata_content:
            logger.error("请提供数据源")
            return False
        #2.举例无效数据源开头
        invalidate_result_str = ("没有菜品信息","查新菜品信息失败")
        return not validata_content.startswith(invalidate_result_str)

    def _splite_content(self,splite_content: str) -> List[str]:
        """
        将数据源进行分割
        :return:
        """
        #1.定义分割器
        try:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
            text_splitter = RecursiveCharacterTextSplitter(chunk_size=100, chunk_overlap=0, separators=["\n"],length_function=len)
            docs = text_splitter.create_documents([splite_content])
            clearn_docs = []
            for doc in docs:
                # a) 提取文档内容
                page_content = doc.page_content
                # b) 对提取出来的文档内容进行数据清晰
                clearn_content =  page_content.strip()
                clearn_docs.append(clearn_content)
            print(f"菜品信息切割后的块个数：{len(clearn_docs)}")
            return clearn_docs
        except:
            logger.error("数据源切割处理失败")
            return []

    def upsert_menu_data(self,menu_data: str = None, batch_size: int = 30,clear_existing: bool = True) -> bool:
        """
        将文本向量存储到PineCone向量数据库（写）
        :param menu_data: 菜品数据
        :param batch_size: 处理batch_size个向量之后再放入向量数据库
        :param clear_existing: 是否清空索引中已有的向量数据
        :return:
        """
        try:
            if not menu_data:
                from langchain_智能点餐.tools.db_tool import get_all_menu_items
                #0.清除现有数据
                if clear_existing:
                    self.clear_index_vectors()
                #1.获取菜品数据
                menu_item_str = get_all_menu_items()
                #2.校验拿到的菜品数据是否有效
                if not self._validate_datasource(menu_item_str):
                    logger.error("数据源无效")
                    return False
                #3.将菜品数据分割
                ebedding_chunks = self._splite_content(menu_item_str)
                if not ebedding_chunks:
                    logger.error("数据源切割处理失败")
                    return False

                #4.得到的chunks进行向量嵌入
                batch= []
                for line_num,chunk in enumerate(ebedding_chunks,1):
                    #a) 获取向量
                    vectors_content = self._ebedding_content(chunk)
                    #b) 判断向量是否获取成功
                    if not vectors_content or len(vectors_content) != self.dimension:
                        logger.error("向量获取失败")
                        return False
                    #c) 在向量插入到向量数据库前先判断索引对象是否存在，如果不存在就无法插入向量数据
                    if not self.index and not self.initialize_connection():
                        logger.error("索引不存在或者请先初始化pinecone向量数据库的索引对象")
                    #d)准备一些元数据，以便于客户端查看，要不然客户端太乱了
                    dish_id_match = re.search(r'菜品ID:(\d+)', chunk)#\d+ 匹配一个或多个数字 (\d+) 捕获组，提取数字部分
                    dish_id = dish_id_match.group(1) if dish_id_match else "" #如果匹配成功，dish_id_match.group(1) 获取数字部分；否则为空字符串
                    menu_medata = {
                        "content": chunk,
                        "line_number": line_num,
                        "dish_id":dish_id,#以上两行代码通过正则表达式拿到了菜品ID
                        "type":"menu_item",
                    }
                    #e)除了以上元数据之外，还要给每条向量数据标识唯一的id
                    unique_vector_id = str(line_num)

                    batch.append((
                        unique_vector_id,
                        vectors_content,
                        menu_medata
                    ))
                    if len(batch) >= batch_size:
                        #f) 批量插入向量数据
                        self.index.upsert(vectors=batch)
                        #g) 到数量了就清空batch列表
                        batch.clear()
                if batch:
                    self.index.upsert(vectors=batch)
                logger.info("切分之后的文本内容成功存储到向量数据库中")
                return True
            else:
                logger.info("开始处理单条菜品数据")
                logger.info("向量化")
                logger.info("插入向量数据库")
                return True


        except Exception as e:
            logger.error(f"批量插入菜品数据失败: {e}")
            return False
    def search_similar_menu_item(self,query:str,top_k:int=2) -> List[Dict[str,Any]]:
        """语义搜索"""
        try:
            #1.确保索引对象存在
            if not self.index and not self.initialize_connection():
                logger.error("索引不存在或者请先初始化pinecone向量数据库的索引对象")
                return []
            #2.把问题向量化
            query_vector = self._ebedding_content(query)
            #3.判断问题向量是否获取成功
            if not query_vector or len(query_vector) != self.dimension:
                logger.error("向量获取失败")
                return []
            #4.执行语义搜索
            similar_result = self.index.query(
                vector = query_vector,
                top_k = top_k,
                include_metadata = True,
            )
            #5.提取相似文档结果
            matches_result =similar_result["matches"]
            if not matches_result:
                logger.error("没有找到相似的菜品数据")
                return []
            final_matches_result = []
            for item in matches_result:
                match_item={
                    "id":item["metadata"]["dish_id"],
                    "score":item["score"],
                    "content":item["metadata"]["content"],
                    "line_number":item["metadata"]["line_number"],
                }
                final_matches_result.append(match_item)
            logger.info(f"成功找到相似菜品数据，共有{len(final_matches_result)}条数据")
            return final_matches_result
        except Exception as e:
            logger.error(f"查询相似菜品数据失败: {e}")
            return []


pinecone_db = PineconeVertorDB()

#定义全局同步向量数据库操作方法
def pinecone_input(menu_data: str = None, clear_existing: bool = True) -> bool:
    """
    将菜品数据输入到Pinecone向量数据库

    Args:
        menu_data: 菜品数据字符串，每行一个菜品的完整信息。如果为None，则从数据库获取
        clear_existing: 是否在插入前清除现有数据，默认为True

    Returns:
        bool: 是否输入成功
    """
    return pinecone_db.upsert_menu_data(menu_data, clear_existing=clear_existing)
#定义全局查询向量数据库中的问题对应的相似向量的文本内容的方法
def search_menu_item(query: str, top_k: int = 2) ->list[str]:
    """
    查询向量数据库中的问题对应的相似向量的文本内容

    Args:
        query: 查询问题
        top_k: 返回的相似菜品数量，默认为2

    Returns:
        list[str]: 相似菜品数据列表
    """
    match_results = pinecone_db.search_similar_menu_item(query, top_k)
    if not match_results:
        return []
    return [item["content"] for item in match_results]

#定义查询向量数据库中的问题对应的相似向量的所有内容的方法,前端展示需要用到
def search_menu_items_with_id(query: str, top_k: int = 2) -> Dict[str, Any]:
    """
     查询向量数据库中的问题对应的相似向量的所有内容
    Args:
        query: str: 查询文本
        top_k: int: 返回的结果数量

    Returns:
        Dict[str,Any]:包含菜品内容列表和真实菜品ID列表的字典
        {
            "contents": [菜品内容列表],
            "ids": [真实菜品ID列表],
            "scores": [相似度分数列表]
        }
    """
    match_results = pinecone_db.search_similar_menu_item(query, top_k)
    if not match_results:
        return []
    return {
        "contents": [item["content"] for item in match_results],
        "ids": [item["id"] for item in match_results],
        "scores": [item["score"] for item in match_results]
    }

if __name__ == '__main__':
    #测试pinecone客户端和索引的创建
    # pinecone_db.initialize_connection()
    #测试菜品数据插入功能
    #pinecone_db.upsert_menu_data()
    #测试菜品数据查询功能
    # results = pinecone_db.search_similar_menu_item(query="请你帮我推荐素菜")
    # for item in results:
    #     print(item)
    similar= search_menu_item("请你帮我推荐素菜",top_k=2)
    for item in similar:
        print(item)
    # #测试菜品数据全局函数查询功能
    # print(search_menu_items_with_id("请你帮我推荐素菜",top_k=2))








































































