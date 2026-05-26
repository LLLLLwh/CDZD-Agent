"""
数据库查询工具模块

该模块提供MySQL数据库连接和查询功能，
专门用于查询menu数据库中的menu_items表的全部信息
自我总结：这是定义了一个连接数据库并且拿到相应结果的工具，首先定义一个连接类DataBaseConnection，在类中需要初始化配置和两个数据库对象，然后再写局部函数initialize_connection和disconnect_connection。
        最重要的是重写__enter__和__exit__，使得这个连接类变成上下文管理对象，就可以自动进行数据库的连接和关闭。最后通过get_all_menu_items获取所有的菜品信息以便于后续向量处理，get_menu_items以便于前端展示
"""
import os
from typing import List,Dict,Any

from dns.rdtypes import ANY
from dotenv import load_dotenv
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
import mysql.connector
load_dotenv()


class DataBaseConnection:
    """
    数据库连接类
    """
    def __init__(self):
        """初始化数据库配置信息"""
        #1.定义了数据库的配置信息
        self.db_host = os.getenv("MYSQL_HOST")
        self.db_port = os.getenv("MYSQL_PORT",3306)
        self.db_user = os.getenv("MYSQL_USER_NAME")
        self.db_password = os.getenv("MYSQL_USER_PASSWORD")
        self.db_name = os.getenv("MYSQL_DB_NAME")
        #2.数据库操作的两个对象
        self.connection = None  # 连接对象
        self.cursor = None  # 游标对象，真正执行SQL的对象

    def initialize_connection(self)->bool:
        """初始化连接对象以及游标对象"""
        try:
            # 1.初始化连接对象
            self.connection = mysql.connector.connect(
                host=self.db_host,
                user=self.db_user,
                password=self.db_password,
                database=self.db_name,
                charset="utf8",
            )
            #2.初始化游标对象
            self.cursor = self.connection.cursor(dictionary= True)#cursor的作用是执行SQL语句并且得到想要的结果，在这里设置以字典类型返回结果
            logger.info(f"数据库{self.db_name}连接初始化成功")
            return True
        except  Exception as e:
            logger.error(f"数据库{self.db_name}连接初始化失败:{e}")
            return  False


    def disconnect_connection(self)->bool:
        """断开数据库连接"""
        try:
            #1.先断开游标对象
            if self.cursor:
                self.cursor.close()
                self.cursor = None
                logger.info("数据库游标对象已断开")
            #2.再断开连接对象
            if self.connection and self.connection.is_connected():
                self.connection.close()
                self.connection = None
                logger.info("数据库连接已断开")
            return True
        except mysql.connector.Error as e:
            logger.error(f"数据库断开连接失败:{e}")
            return  False


    #现在需要重写两个方法：__enter__和__exit__,把DataBaseConnection变成上下文管理对象，这两个方法会在with语句中自动执行，要不然每次连接数据库都要写，会很多重复代码
    def __enter__(self):
        """
        上下文管理对象入口
        调用时机:实例化之后，在with代码块执行前
        返回值：一定是一个上下文对象(自己)
        """
        if self.initialize_connection():
            logger.info("数据库连接初始化成功")
            return self
        else:
            logger.error("数据库连接初始化失败")
            raise Exception
    def __exit__(self, exc_type, exc_val, exc_tb):
        """
        上下文管理对象出口
        调用时机：with代码块执行完毕
        参数：
            exc_type:异常类型
            exc_val:异常类型对应的具体说明
            exc_tb:记录那个模块 哪一行代码出现的异常 (栈的跟踪)
        """
        self.disconnect_connection()

        if exc_type:
            logger.error(f"数据库操作异常:{exc_type}")
            logger.error(f"异常信息:{exc_val}")
            logger.error(f"异常位置:{exc_tb}")
        return  False

def get_all_menu_items()->str:
    """
    作用：查询menu_items中的所有数据，并且对每一条菜品信息用换行符（\n）连接，最后形成一个大字符串以便于向量化
    """
    try:
        with DataBaseConnection() as db:#拿到数据库连接对象
            # 1.定义SQL
            query_sql = """
            SELECT
                id, dish_name, price, description, category,
                spice_level, flavor, main_ingredients, cooking_method,
                is_vegetarian, allergens, is_available
            FROM menu_items
            WHERE is_available = 1
            ORDER BY category, dish_name
            """
            # 2.执行SQL
            db.cursor.execute(query_sql)
            menu_items = db.cursor.fetchall()
            # 3.格式化结果
            if not menu_items:
                logger.info("没有菜品信息")
                return "没有菜品信息"
            menu_items_strings = []
            for item in menu_items:
                #3.1格式化辣度级别，使得数字1编码为中文
                spice_level_mapping = {0: "无辣", 1: "微辣", 2: "中辣", 3: "特辣"}
                format_spice_level = spice_level_mapping.get(item.get("spice_level"), "暂无辣度级别")
                #3.2格式化是否为素食，使得数字1编码为中文
                format_is_vegetarian ="是" if item.get("is_vegetarian") else "否"
                #3.3清洗菜品描述、主要食材和过敏原，把逗号前后的空格去掉，以免影响向量化
                fomat_description =item.get("description") if item.get("description", "").strip() else "暂无描述"
                fomat_main_ingredients = item.get("main_ingredients") if item.get("main_ingredients", "").strip() else "暂无主要食材"
                fomat_allergens = item.get("allergens") if item.get("allergens", "").strip() else "暂无过敏源"
                #拼接菜品信息
                menu_items_string = f"菜品ID:{item['id']}|菜品名称:{item['dish_name']}|价格:¥{item['price']:.2f}|菜品描述:{fomat_description}|分类:{item['category']}|辣度:{format_spice_level}|口味:{item['flavor']}|主要食材:{fomat_main_ingredients}|烹饪方法:{item['cooking_method']}|素食:{format_is_vegetarian}|过敏原:{fomat_allergens}"
                menu_items_strings.append(menu_items_string)
            # 4.返回结果
            return "\n".join(menu_items_strings)
    except Exception as e:
        logger.error(f"所有菜品信息查询异常:{e}")
        return "查新菜品信息失败"

def get_menu_items()->List[Dict[str, Any]]:
    """
    作用：将数据库的菜品信息处理为字典构成的列表以便后续前端进行展示
    """
    try:
        with DataBaseConnection() as db:
            # 1.定义SQL
            query_sql="""
            SELECT
                id, dish_name, price, description, category,
                spice_level, flavor, main_ingredients, cooking_method,
                is_vegetarian, allergens, is_available
            FROM menu_items
            WHERE is_available = 1
            ORDER BY category, dish_name
            """
            # 2.执行SQL
            db.cursor.execute(query_sql)
            # 3.获取结果
            menu_items_result = db.cursor.fetchall()
            if not menu_items_result:
                logger.info("没有菜品信息")
                return []
            menu_items_list = []
            for item in menu_items_result:
                # 辣度等级转换
                spice_levels = {0: "不辣", 1: "微辣", 2: "中辣", 3: "重辣"}
                spice_text = spice_levels.get(item['spice_level'], "未知")

                # 处理数据
                processed_item = {
                    "id": item['id'],
                    "dish_name": item['dish_name'],
                    "price": float(item['price']),
                    "formatted_price": f"¥{item['price']:.2f}",
                    "description": item['description'] or "暂无描述",
                    "category": item['category'],
                    "spice_level": item['spice_level'],
                    "spice_text": spice_text,
                    "flavor": item['flavor'] or "暂无口味",
                    "main_ingredients": item['main_ingredients'] or "暂无主要食材",
                    "cooking_method": item['cooking_method'] or "暂无烹饪方法",
                    "is_vegetarian": bool(item['is_vegetarian']),
                    "vegetarian_text": "是" if item['is_vegetarian'] else "否",
                    "allergens": item['allergens'] if item['allergens'] and item['allergens'].strip() else "暂无过敏原",
                    "is_available": bool(item['is_available'])
                }
                menu_items_list.append(processed_item)
            logger.info(f"成功获取菜品信息，共有{len(menu_items_list)}道菜品")
            return menu_items_list
    except Exception as e:
        logger.error(f"获取菜品信息异常:{e}")
        return []







def test():
    with DataBaseConnection() as db:
        # 业务逻辑（定义SQL 执行SQL）
        db.cursor.execute("select 1")
        test_res = db.cursor.fetchall()
        if test_res:
            print(f"测试数据库连接成功，且查询结果是：{test_res}")
        else:
            print(f"测试数据库连接失败")


if __name__ == '__main__':
    memu_item_list = get_menu_items()
    for index,item in enumerate(memu_item_list):
        print(f"当前是第{index+1}个菜品.对应的结果是:{item}")