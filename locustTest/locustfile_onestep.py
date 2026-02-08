"""
单接口测试 - 测试一次性完整接口 /api/analyze-and-answer
推荐使用此接口，性能更好
支持从多张图片中随机选择
"""
import json
import os
import random
from locust import HttpUser, task, between

def load_test_images():
    """加载所有测试图片的base64数据"""
    images = []
    
    # 尝试加载images目录下的所有图片
    image_dir = "images"
    if os.path.exists(image_dir):
        for i in range(1, 10):  # 尝试加载test_image1到test_image9
            image_path = os.path.join(image_dir, f"test_image{i}_base64.txt")
            if os.path.exists(image_path):
                try:
                    with open(image_path, 'r') as f:
                        image_data = f.read().strip()
                        if image_data:
                            images.append({
                                "name": f"test_image{i}",
                                "data": image_data
                            })
                            print(f"✓ 加载测试图片: {image_path}")
                except Exception as e:
                    print(f"✗ 加载图片失败 {image_path}: {e}")
    
    # 如果images目录没有图片，尝试加载根目录的单个图片
    if not images:
        fallback_paths = [
            "test_image_base64.txt",
            "locustTest/test_image_base64.txt"
        ]
        for path in fallback_paths:
            if os.path.exists(path):
                try:
                    with open(path, 'r') as f:
                        image_data = f.read().strip()
                        if image_data:
                            images.append({
                                "name": "test_image",
                                "data": image_data
                            })
                            print(f"✓ 加载测试图片: {path}")
                            break
                except Exception as e:
                    print(f"✗ 加载图片失败 {path}: {e}")
    
    return images


class OneStepUser(HttpUser):
    """测试一次性完整接口"""
    
    wait_time = between(1, 3)
    
    # 类变量：所有用户共享的测试图片列表
    test_images = []
    
    def on_start(self):
        """初始化时加载测试图片（只加载一次）"""
        if not OneStepUser.test_images:
            OneStepUser.test_images = load_test_images()
            if OneStepUser.test_images:
                print(f"✓ 共加载 {len(OneStepUser.test_images)} 张测试图片")
            else:
                print("✗ 警告: 未找到测试图片，将跳过测试")
    
    @task(1)
    def test_analyze_and_answer(self):
        """测试 /api/analyze-and-answer 一次性完整接口"""
        
        if not OneStepUser.test_images:
            return
        
        # 随机选择一张图片
        selected_image = random.choice(OneStepUser.test_images)
        
        with self.client.post(
            "/api/analyze-and-answer",
            json={
                "image_base64": selected_image["data"],
            },
            catch_response=True,
            name="/api/analyze-and-answer",
            timeout=300  # 5分钟超时
        ) as response:
            if response.status_code == 200:
                try:
                    result = response.json()
                    
                    # 验证响应格式
                    if "visual_analysis" in result and "answer" in result:
                        response.success()
                        # print(f"✓ 一次性接口成功 (图片: {selected_image['name']})")
                    else:
                        response.failure(f"响应格式错误: {result}")
                        
                except json.JSONDecodeError as e:
                    response.failure(f"JSON解析失败: {e}")
            else:
                response.failure(f"HTTP {response.status_code}: {response.text[:200]}")
