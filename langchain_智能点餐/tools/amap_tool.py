"""
高德地图工具模块

该模块提供高德地图的API调用功能，
用于获取地图上的地点信息、路线规划等
"""
import logging
from dataclasses import dataclass

from requests import RequestException
from requests.adapters import HTTPAdapter
from typer import params
from urllib3 import Retry
from typing import Dict,Any,Optional,Literal,Union
import requests
import json
import os
from dotenv import load_dotenv
load_dotenv()
PathInputModel = Literal["1","2","3"]
PathModel = Literal["walking","electrobike","driving"]

# 路径模式转换工具
class PathModeConverter:
    """路径模式转换工具类"""

    # 映射关系  外部输入的路径模式 -> 内部使用的路径模式
    MODE_MAPPING = {
        "1": "walking",
        "2": "electrobike",
        "3": "driving",

    }

    @classmethod
    def to_mode(cls, mode_input: Union[PathInputModel]) -> PathModel:
        """将输入的模式转换为内部使用的模式"""

        if mode_input in cls.MODE_MAPPING:
            return cls.MODE_MAPPING[mode_input]
        else:
            raise ValueError(f"不支持的路径模式: {mode_input}，支持的模式: {list(cls.MODE_MAPPING.keys())}")



@dataclass  #快速的给对象做一些赋值，减少代码重复
class Amapconfig:
    AMAP_API_KEY = os.getenv("AMAP_API_KEY")
    MERCHANT_LONGITUDE = os.getenv("MERCHANT_LONGITUDE")
    MERCHANT_LATITUDE = os.getenv("MERCHANT_LATITUDE")
    DELIVERY_RADIUS = int(os.getenv("DELIVERY_RADIUS"))#最大配送范围
    DEFAULT_PATH_MODE = os.getenv("DEFAULT_PATH_MODE")

    def __post_init__(self):
        """自动调用， 前提就是类被修饰器dataclass修饰"""
        if self.AMAP_API_KEY is None:
            raise ValueError("请设置高德地图API密钥")
#创建配置实例
config  = Amapconfig()
def create_session_with_retries():
    """创建带重试机制的requests会话"""
    #1.创建session对象，一个能记住状态、能自动重试、访问更快的持久化连接对象
    session = requests.Session()
    #2.设置重试机制
    retry_strategy=Retry(
        total=3,#重试次数（不包含第一次请求）
        backoff_factor=1,#每次重试的间隔时间，backoff_factor是退避因子，(backoff_factor * (2 ^ (num_retries - 1)))
        status_forcelist=[429,500,502,503,504],#需要重试的HTTP状态码 429:请求过快 5xx系列的状态码都是服务内部出现的问题
    )
    #3.创建Http适配器，把重试规则，装进联网通道（适配器）
    adapter = HTTPAdapter(max_retries=retry_strategy)
    #4.将适配器添加到session对象中
    session.mount('https://',adapter)
    session.mount('http://',adapter)
    return session


def safe_request(base_url: str, params: dict) -> Optional[Dict]:
    """安全的HTTP请求，处理重试和SSL降级"""
    session = create_session_with_retries()
    try:
        response = session.get(base_url, params=params, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.SSLError: #SSL协议过期或者错误，就降为HTTP请求
        try:
            http_url = base_url.replace("https://", "http://")
            response = session.get(http_url, params=params, timeout=10)
            response.raise_for_status() #这个函数功能内部是如果遇到（400--600)之间的状态码错误，会raise异常
            return response.json()# 解析相应结果
        except requests.exceptions.RequestException as e:# 将为HTTP还是失败，那就是没招了
            logging.error(f"HTTP协议的请求发送失败，原因是{e}")
            raise RequestException(f"HTTP请求失败: {e}")
    except requests.exceptions.RequestException as e:#可能HTTPS协议的网络连接都没建立或者建立连接之后网络/读取超时
        logging.error(f"HTTPS协议的请求发送失败，原因是{e}")
        raise RequestException(f"HTTPS请求失败: {e}")
    except json.JSONDecodeError as e:#response.json()JSON解析失败
        logging.error(f"解析相应结果时失败，原因是{e}")
        raise json.JSONDecodeError(f"JSON解析错误: {e}")


def geocode_address(address: str) -> Dict[str,Any]:
    """
    地理编码功能 将地址转换为坐标
    Args:
       address: 用户输入要查询的地址
    Returns:
        Dict: 地理编码结果 包含格式化后的地址、经纬度
    """
    try:
        #1.构建请求URL
        request_url="https://restapi.amap.com/v3/geocode/geo"
        #2.构建请求参数
        params={
            "address": address,
            "key": os.getenv("AMAP_API_KEY")
        }
        #3.发送请求，得到相应
        response = safe_request(request_url, params)

        #4.解析响应结果
        #4.1如果响应失败
        if response.get("status") != "1":
            return {
                "success": False,
                "message": response.get("info")
            }
        #4.2如果响应成功
        geocodes = response.get("geocodes")[0]
        return {
            "success": True,
            "formatted_address": geocodes.get("formatted_address"),
            "location": geocodes.get("location")
        }
    except Exception as e:
        logging.error(f"调用高德地图进行地理编码失败，原因是{e}")
        raise e


def calculate_distance(origin_location: str, destination_location: str,
                       path_mode_input: PathInputModel ) -> Dict[str,Any]:
    """
    不同的路径模式计算两个地点之间的距离和预计时间

    Args:
        origin_location: 起点经纬度
        destination_location:  终点经纬度
        path_mode_input:  路径模式，1:步行，2:骑行，3:驾车

    Returns:
        Dict: 路径结果，包含路径模式、距离、预计时间等

    """
    try:
        #1.判断高德地图的密钥是否设置
        if config.AMAP_API_KEY is None:
            raise ValueError("请设置高德地图API密钥")
        #2. 将前端传入的模式转换成内部使用的模式
        inner_model = PathModeConverter.to_mode(path_mode_input)
        #3.构建请求URL
        path_endpoint ={
            "walking":"https://restapi.amap.com/v5/direction/walking",
            "electrobike": "https://restapi.amap.com/v5/direction/electrobike",
            "driving": "https://restapi.amap.com/v5/direction/driving"
        }
        #4.构建请求参数
        params = {
            "key" : config.AMAP_API_KEY,
            "origin": origin_location,
            "destination": destination_location,
        }
        if inner_model == "driving":
            params["show_fields"] = "cost"
        #5.发送请求，得到相应
        response = safe_request(path_endpoint[inner_model], params)
        #6.解析响应结果
        if response.get("status") != "1":
            return {
                "success": False,
                "message": response.get("info")
            }
        path = response["route"]["paths"][0]
        duration = path["duration"] if inner_model == "electrobike" else path["cost"]["duration"]
        return {
            "success": True,
            "distance": int(path["distance"]),
            "duration": int(duration),
        }

    except Exception as e:
        logging.error(f"调用高德地图进行路径规划失败，原因是{e}")
        raise e


    
def check_delivery_range(address: str, path_mode_input: PathInputModel =  None) -> Dict[str,Any]:
    """检查地址是否在配送范围内

    Args:
        address: 用户输入的地址

        path_mode_input: 路径模式，支持 "1"(walking), "2"(bicycling), "3"(driving)。如果为None则使用配置的默认模式

    Returns:
          包含检查结果的 Dict 对象
    """
    #1.获取目的地的坐标
    try:
        geocode_result = geocode_address(address)
        if not geocode_result["success"]:
            return {
                "status":"fail",
                "message": geocode_result["message"]
            }
        #2.调用距离函数
        origin_location = f"{config.MERCHANT_LONGITUDE},{config.MERCHANT_LATITUDE}"
        calculate_distance_result =calculate_distance(origin_location,geocode_result["location"],
                                                      path_mode_input=path_mode_input or config.DEFAULT_PATH_MODE)
        #3.解析结果
        if not calculate_distance_result["success"]:
            return {
                "status": "fail",
                "message": calculate_distance_result["message"]
            }
        distance_km = calculate_distance_result["distance"] / 1000
        delivery_radius_km = config.DELIVERY_RADIUS / 1000
        in_range = distance_km <= delivery_radius_km
        return {
            "status": "success",
            "in_range": in_range,
            "distance":distance_km,
            "duration": int(calculate_distance_result["duration"]),
            "formatted_address": geocode_result['formatted_address'],
            "message": (
                f"配送地址：{geocode_result['formatted_address']}\n"
                f"配送距离：{distance_km:.2f}公里\n"
                f"配送状态：{'在配送范围内' if in_range else '超出配送范围'}"
            )
        }
    except Exception as e:
        logging.error(f"检查地址配送范围失败，原因是{e}")
        raise e



if __name__ == '__main__':
    # print(geocode_address("长沙理工大学金盆岭校区"))#'湖南省长沙市天心区长沙理工大学(公交站)金盆岭校区''location': '112.974037,28.154389'
    #print(geocode_address("长沙市凯德广场"))#'湖南省长沙市雨花区凯德广场''location': '112.995327,28.154260'
   # print(calculate_distance("112.974037,28.154389", "112.995327,28.154260",))
    # 不同模式的使用
    pass
    test_address = "湖南省长沙市雨花区凯德广场"  # 测试地址
    print("\n=== 测试不同路径模式 ===")
    # 测试步行模式 (1)
    print("\n1. 步行模式测试:")
    result1 = check_delivery_range(test_address, "1")
    minutes = result1['duration'] // 60
    seconds = result1['duration'] % 60
    print(f"步行模式距离: {result1['distance']}公里 时间: {result1['duration']}秒 ({minutes}分{round(seconds, 2)}秒)")
    print(f"是否在配送范围内: {result1['message']}")

    # 测试骑行模式 (2)
    print("\n2. 骑行模式测试:")
    result2 = check_delivery_range(test_address, "2")
    minutes = result1['duration'] // 60
    seconds = result1['duration'] % 60
    print(f"步行模式距离: {result2['distance']}公里 时间: {result2['duration']}秒 ({minutes}分{round(seconds, 2)}秒)")
    print(f"是否在配送范围内: {result2['message']}")

    # 测试驾车模式 (3)
    print("\n3. 驾车模式测试:")
    result3 = check_delivery_range(test_address, "3")
    minutes = result3['duration'] // 60
    seconds = result3['duration'] % 60
    print(f"步行模式距离: {result3['distance']}公里 时间: {result3['duration']}秒 ({minutes}分{round(seconds, 2)}秒)")
    print(f"是否在配送范围内:\n {result3['message']}")



