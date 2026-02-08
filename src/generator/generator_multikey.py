"""
生成模块 - 支持多API密钥轮询
提升并发处理能力
"""
import os
import re
from typing import List, Dict, Any, Optional
from openai import OpenAI
from google import genai
from google.genai import types
from config.config import GENERATOR_CONFIG, MODELS, ACTIVE_MODELS, PROMPT_CONFIG, ARK_API_KEYS, MAX_CONCURRENT_PER_KEY
from src.utils.api_key_manager import APIKeyManager


class GeneratorMultiKey:
    """
    支持多密钥的生成器
    自动轮询使用多个API密钥以提升并发能力
    """
    
    def __init__(self):
        # 初始化客户端字典
        self.clients = {}
        self.api_key_managers = {}  # 每个模型的密钥管理器
        
        # 初始化配置参数
        self.temperature = GENERATOR_CONFIG.get("temperature", 0.7)
        self.max_tokens = GENERATOR_CONFIG.get("max_tokens", 2000)
        
        # 设置默认系统提示词
        self._system_prompt = PROMPT_CONFIG["system"]["default"]
        
        # 设置当前激活的模型
        self.active_model = ACTIVE_MODELS.get("language")
        
        # 初始化语言模型客户端
        self._init_language_clients()

    def _init_language_clients(self):
        """初始化语言模型客户端和密钥管理器"""
        language_models = MODELS.get("language_models", {})
        
        # 初始化所有已配置的语言模型
        for model_name, model_config in language_models.items():
            try:
                # 检查是否有多密钥配置（火山引擎 - 包括所有volcengine开头的模型）
                if model_name.startswith("volcengine") and len(ARK_API_KEYS) > 1:
                    # 使用多密钥管理器
                    self.api_key_managers[model_name] = APIKeyManager(
                        ARK_API_KEYS,
                        max_concurrent_per_key=MAX_CONCURRENT_PER_KEY
                    )
                    print(f"✓ Generator: {model_name} 启用多密钥模式，共 {len(ARK_API_KEYS)} 个密钥")
                    
                    # 标记为多密钥模式
                    self.clients[model_name] = {
                        "type": "openai",
                        "config": model_config,
                        "multi_key": True
                    }
                    
                elif model_config["type"] == "openai":
                    # 单密钥模式
                    self.clients[model_name] = {
                        "client": OpenAI(
                            api_key=model_config["api_key"],
                            base_url=model_config["base_url"],
                        ),
                        "config": model_config,
                        "type": "openai",
                        "multi_key": False
                    }
                    print(f"✓ Generator: 已初始化语言模型: {model_name} (单密钥模式)")
                    
                elif model_config["type"] == "google":
                    # Google Gemini
                    genai_client = genai.Client(api_key=model_config["api_key"])
                    self.clients[model_name] = {
                        "client": genai_client,
                        "config": model_config,
                        "type": "google",
                        "multi_key": False
                    }
                    print(f"✓ Generator: 已初始化语言模型: {model_name} (单密钥模式)")
                    
            except Exception as e:
                print(f"✗ 初始化语言模型{model_name}失败: {e}")
        
        # 如果当前激活的模型未成功初始化，尝试使用任何可用的模型
        if self.active_model not in self.clients and self.clients:
            self.active_model = next(iter(self.clients.keys()))
            print(f"⚠ 激活的模型{ACTIVE_MODELS.get('language')}不可用，使用{self.active_model}作为替代")

    def _create_prompt(self, query: str, documents: List[Dict[str, Any]]) -> str:
        """创建提示词"""
        context = "\n\n".join([doc["content"] for doc in documents])
        prompt = f"""基于以下参考信息回答问题。如果参考信息中没有相关内容，请说明无法回答。\n\n参考信息：\n{context}\n\n问题：{query}\n\n回答："""
        return prompt
    
    def generate(self, query: str, documents: List[Dict[str, Any]], model_name: str = None) -> str:
        """
        生成回答（支持多密钥）
        
        Args:
            query: 用户查询
            documents: 相关文档列表
            model_name: 可选，指定使用的模型名称，默认使用active_model
            
        Returns:
            生成的回答文本
        """
        prompt = self._create_prompt(query, documents)
        model_to_use = model_name or self.active_model
        
        # 如果指定的模型不可用，使用默认模型
        if model_to_use not in self.clients:
            print(f"⚠ 指定的模型{model_to_use}不可用，尝试使用默认模型{self.active_model}")
            model_to_use = self.active_model
            
            if model_to_use not in self.clients and self.clients:
                model_to_use = next(iter(self.clients.keys()))
                print(f"⚠ 默认模型也不可用，使用{model_to_use}作为替代")
        
        # 如果没有任何可用模型
        if not self.clients:
            return "错误: 没有可用的语言模型。请检查配置。"
        
        # 检查是否为多密钥模式
        client_info = self.clients[model_to_use]
        
        if client_info.get("multi_key"):
            # 多密钥模式
            answer = self._generate_with_multi_key(prompt, model_to_use, client_info)
        else:
            # 单密钥模式
            answer = self._generate_with_single_key(prompt, client_info)
        
        # 如果主模型失败，尝试备用模型
        if answer and answer.startswith("错误:"):
            print(f"⚠ 主模型 {model_to_use} 失败，尝试备用模型...")
            for backup_model, backup_info in self.clients.items():
                if backup_model == model_to_use:  # 跳过已失败的主模型
                    continue
                
                try:
                    print(f"→ 尝试备用模型: {backup_model}")
                    backup_answer = self._generate_with_single_key(prompt, backup_info)
                    
                    if backup_answer and not backup_answer.startswith("错误:"):
                        answer = backup_answer
                        print(f"✓ 备用模型 {backup_model} 成功")
                        break
                except Exception as e:
                    print(f"✗ 备用模型 {backup_model} 失败: {e}")
        
        # 构建引用信息
        references = []
        for idx, doc in enumerate(documents, 1):
            meta = doc.get("metadata", {})
            source = meta.get("source", "未知文件")
            page = meta.get("page", None)
            chunk_id = meta.get("chunk_id", None)
            img_path = meta.get("img_path", None)
            ref = f"[{idx}] 文件: {source}"
            if page is not None:
                ref += f", 页码: {page}"
            if chunk_id is not None:
                ref += f", chunk_id: {chunk_id}"
            if img_path:
                ref += f", 图片: {img_path}"
            references.append(ref)
        
        if references:
            answer += "\n\n参考资料：\n" + "\n".join(references)
        
        # 若涉及图片chunk，自动在答案中用Markdown格式引用图片
        for doc in documents:
            meta = doc.get("metadata", {})
            img_path = meta.get("img_path", None)
            if img_path and isinstance(img_path, str) and not img_path.startswith("data:"):
                answer += f"\n\n![]({img_path})"
        
        return answer
    
    def _generate_with_multi_key(self, prompt: str, model_name: str, client_info: Dict) -> str:
        """使用多密钥模式生成回答 - 支持自动重试所有可用密钥"""
        manager = self.api_key_managers[model_name]
        
        # 获取当前模型要使用的model_id（从配置中获取）
        target_model_id = client_info["config"]["model_id"]
        
        # 🔧 改进：尝试所有可用的密钥，直到成功或全部失败
        max_retries = len(manager.api_keys)  # 最多尝试所有密钥
        attempted_keys = set()  # 记录已尝试的密钥
        
        for attempt in range(max_retries):
            # 使用随机策略获取密钥，避免多进程都选择同一个密钥
            key_info = manager.get_available_key(strategy="random")
            
            if not key_info:
                print(f"✗ 尝试 {attempt + 1}/{max_retries}: 所有API密钥都不可用或已达到并发限制")
                break
            
            key_name, api_key = key_info
            
            # 如果这个密钥已经尝试过，跳过
            if key_name in attempted_keys:
                manager.release_key(key_name, success=True)  # 释放密钥
                continue
            
            attempted_keys.add(key_name)
            
            try:
                print(f"→ 尝试使用密钥: {key_name} (尝试 {attempt + 1}/{max_retries}), 模型: {target_model_id}")
                
                # 创建临时客户端
                client = OpenAI(
                    api_key=api_key,
                    base_url=client_info["config"]["base_url"],
                )
                
                # 生成回答 - 使用配置中指定的model_id，而不是密钥配置中的
                messages = [
                    {"role": "system", "content": self._system_prompt},
                    {"role": "user", "content": prompt}
                ]
                
                completion = client.chat.completions.create(
                    model=target_model_id,  # 使用配置中的model_id
                    messages=messages,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens
                )
                
                answer = completion.choices[0].message.content
                
                # 如果成功获取回答
                if answer:
                    # 释放密钥（成功）
                    manager.release_key(key_name, success=True)
                    print(f"✓ 密钥 {key_name} 生成回答成功")
                    return answer
                else:
                    # 回答为空，尝试下一个密钥
                    manager.release_key(key_name, success=False, error="返回结果为空")
                    print(f"⚠ 密钥 {key_name} 返回结果为空，尝试下一个密钥...")
                    
            except Exception as e:
                # 释放密钥（失败）
                error_msg = str(e)
                manager.release_key(key_name, success=False, error=error_msg)
                print(f"✗ 密钥 {key_name} 生成回答失败: {error_msg}")
                
                # 检查是否是限流错误（429）
                if "429" in error_msg or "SetLimitExceeded" in error_msg or "TooManyRequests" in error_msg:
                    print(f"  → 密钥 {key_name} 达到限流，尝试下一个密钥...")
                    continue
                # 检查是否是额度不足的错误
                elif "insufficient_quota" in error_msg.lower() or "quota" in error_msg.lower():
                    print(f"  → 密钥 {key_name} 额度不足，尝试下一个密钥...")
                    continue
                else:
                    # 其他错误也继续尝试下一个密钥
                    print(f"  → 尝试下一个密钥...")
                    continue
        
        # 所有密钥都失败了
        print(f"✗ 所有 {len(attempted_keys)} 个密钥都无法生成回答")
        return "错误: 所有API密钥都不可用，请稍后重试。"
    
    def _generate_with_single_key(self, prompt: str, client_info: Dict) -> str:
        """使用单密钥模式生成回答"""
        try:
            client_type = client_info["type"]
            
            if client_type == "openai":
                return self._generate_with_openai_client(prompt, client_info)
            elif client_type == "google":
                return self._generate_with_google_client(prompt, client_info)
            else:
                return f"错误: 不支持的客户端类型 {client_type}"
                
        except Exception as e:
            print(f"✗ 生成回答时出错: {e}")
            return f"抱歉，生成回答时出现错误: {str(e)}"
    
    def _generate_with_openai_client(self, prompt: str, client_info: Dict) -> str:
        """使用OpenAI兼容客户端生成回答"""
        messages = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": prompt}
        ]
        
        client = client_info["client"]
        config = client_info["config"]
        
        completion = client.chat.completions.create(
            model=config["model_id"],
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens
        )
        
        return completion.choices[0].message.content
    
    def _generate_with_google_client(self, prompt: str, client_info: Dict) -> str:
        """使用Google Gemini客户端生成回答"""
        client = client_info["client"]
        prompt = self.clean_prompt_for_api(prompt)
        
        generation_config = types.GenerateContentConfig(
            system_instruction=self._system_prompt,
            temperature=self.temperature,
        )
        
        response = client.models.generate_content(
            model=client_info["config"]["model_id"],
            contents=[prompt],
            config=generation_config,
        )
        
        if hasattr(response, 'text'):
            return response.text
        else:
            return str(response)
    
    def clean_prompt_for_api(self, text: str) -> str:
        """清理提示词，移除Markdown格式"""
        # 将所有换行符替换为单个空格
        cleaned_text = text.replace('\n', ' ')
        # 移除Markdown加粗标记
        cleaned_text = cleaned_text.replace('**', '')
        # 移除Markdown列表项标记
        cleaned_text = re.sub(r'\*\s*', '', cleaned_text)
        # 将多个连续的空格替换为单个空格
        cleaned_text = re.sub(r'\s+', ' ', cleaned_text)
        # 移除首尾空格
        cleaned_text = cleaned_text.strip()
        return cleaned_text
    
    def get_statistics(self) -> Dict:
        """获取所有密钥管理器的统计信息"""
        stats = {}
        for model_name, manager in self.api_key_managers.items():
            stats[model_name] = manager.get_statistics()
        return stats
