import chromadb
from chromadb.config import Settings
from typing import List, Dict, Any, Optional
import os
import signal
from contextlib import contextmanager
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

@contextmanager
def timeout(seconds):
    """超时上下文管理器"""
    def timeout_handler(signum, frame):
        raise TimeoutError(f"操作超时（{seconds}秒）")
    
    # 设置信号处理器
    old_handler = signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(seconds)
    
    try:
        yield
    finally:
        # 恢复原来的信号处理器
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)


class ChromaStore:
    """
    Chroma向量存储类
    用于将文本及其向量、元数据存储到Chroma数据库，并支持向量检索、删除集合、统计数量等操作。
    """
    def __init__(self, persist_directory: Optional[str] = None, collection_name: str = "rag_collection", vector_dim: int = 768):
        """
        初始化Chroma存储对象
        :param persist_directory: Chroma持久化目录，默认为当前工作目录下chroma_db
        :param collection_name: 集合名称，默认为rag_collection
        :param vector_dim: 向量维度，默认768
        """
        self.persist_directory = persist_directory or os.path.join(os.getcwd(), "chroma_db")
        self.collection_name = collection_name
        self.vector_dim = 3072
        
        print(f"初始化ChromaDB客户端...")
        print(f"  - 持久化目录: {self.persist_directory}")
        print(f"  - 集合名称: {self.collection_name}")
        
        try:
            # 检查是否使用 HTTP 模式（用于多进程环境）
            chroma_host = os.getenv("CHROMA_HOST", None)
            chroma_port = os.getenv("CHROMA_PORT", "8000")
            
            if chroma_host:
                # 使用 HTTP 客户端模式（多进程安全）
                print(f"  - 使用 HTTP 客户端模式")
                print(f"  - 服务器地址: {chroma_host}:{chroma_port}")
                self.client = chromadb.HttpClient(
                    host=chroma_host,
                    port=int(chroma_port)
                )
                self.is_http_mode = True
            else:
                # 使用本地持久化模式（单进程）
                print(f"  - 使用本地持久化模式")
                print(f"  - ⚠️ 警告: 多进程环境下可能出现锁定问题")
                print(f"  - 建议: 设置 CHROMA_HOST 环境变量使用 HTTP 模式")
                self.client = chromadb.PersistentClient(path=self.persist_directory)
                self.is_http_mode = False
            
            print(f"  - ChromaDB客户端初始化成功")
        except Exception as e:
            print(f"  - ChromaDB客户端初始化失败: {e}")
            raise
        
        self.collection = self._get_or_create_collection()

    def _get_or_create_collection(self):
        """
        获取或创建Chroma集合（collection）
        :return: 集合对象
        """
        try:
            print(f"  - 检查集合是否存在...")
            collections = self.client.list_collections()
            collection_names = [c.name for c in collections]
            print(f"  - 现有集合: {collection_names}")
            
            if self.collection_name in collection_names:
                print(f"  - 获取现有集合: {self.collection_name}")
                return self.client.get_collection(self.collection_name)
            else:
                print(f"  - 创建新集合: {self.collection_name}")
                return self.client.create_collection(self.collection_name)
        except Exception as e:
            print(f"  - 获取或创建集合失败: {e}")
            import traceback
            traceback.print_exc()
            raise

    def add_documents(self, documents: List[Dict[str, Any]]) -> bool:
        """
        批量添加文档到Chroma集合
        :param documents: 文档列表，每个文档需包含content、embedding、metadata字段
        :return: 添加成功返回True，否则False
        """
        try:
            # 过滤无效文档
            valid_documents = [
                doc for doc in documents 
                if "embedding" in doc and doc.get("content") is not None
            ]
            
            if len(valid_documents) < len(documents):
                print(f"警告: 过滤掉 {len(documents) - len(valid_documents)} 个无效文档")
            
            if not valid_documents:
                print("警告: 没有有效的文档可以添加")
                return True

            # 使用 UUID 生成唯一 ID，避免调用 get_document_count()
            import uuid
            ids = [str(uuid.uuid4()) for _ in range(len(valid_documents))]
            embeddings = [doc["embedding"] for doc in valid_documents]
            
            # 处理metadata，确保所有值都是Chroma支持的类型
            metadatas = []
            for doc in valid_documents:
                cleaned_metadata = self._clean_metadata(doc["metadata"])
                metadatas.append(cleaned_metadata)
            
            documents_content = [doc["content"] for doc in valid_documents]
            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                metadatas=metadatas,
                documents=documents_content
            )
            return True
        except Exception as e:
            print(f"Chroma批量添加文档时出错: {str(e)}")
            return False
    
    def _clean_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        清理metadata，确保所有值都是Chroma支持的类型（str, int, float, bool, None）
        :param metadata: 原始metadata
        :return: 清理后的metadata
        """
        cleaned = {}
        for key, value in metadata.items():
            if value is None:
                cleaned[key] = None
            elif isinstance(value, (str, int, float, bool)):
                cleaned[key] = value
            elif isinstance(value, list):
                # 将列表转换为逗号分隔的字符串
                cleaned[key] = ", ".join(str(item) for item in value if item is not None)
            elif isinstance(value, dict):
                # 将字典转换为JSON字符串
                import json
                cleaned[key] = json.dumps(value, ensure_ascii=False)
            else:
                # 其他类型转换为字符串
                cleaned[key] = str(value)
        return cleaned

    # def search(self, query: str, query_vector: List[float], top_k: int = 5) -> List[Dict[str, Any]]:
    #     """
    #     基于向量的相似度检索
    #     :param query: 查询文本（未用，仅为接口兼容）
    #     :param query_vector: 查询向量
    #     :param top_k: 返回最相似的文档数量
    #     :return: 检索到的文档列表，每个包含content、embedding、metadata
    #     """
    #     try:
    #         results = self.collection.query(
    #             query_embeddings=[query_vector],
    #             n_results=top_k,
    #             # include=["documents", "embeddings", "metadatas"]
    #         )
    #         docs = []
    #         indicator_docs = []  # 指标文档
    #         general_docs = []    # 通用文档
    #         for i in range(len(results["ids"][0])):
    #             # 恢复metadata中的列表类型数据
    #             metadata = self._restore_metadata(results["metadatas"][0][i])
    #             docs.append({
    #                 "content": results["documents"][0][i],
    #                 "metadata": metadata,
    #                 "distance": results["distances"][0][i],  # 可选：加上距离，便于后续排序或调试
    #                 "id": results["ids"][0][i]
    #             })
    #         return docs
    #     except Exception as e:
    #         print(f"Chroma搜索时出错: {str(e)}")
    #         return []

    def search(self, query: str, query_vector: List[float], top_k: int = 10) -> List[Dict[str, Any]]:
        """
        基于向量的相似度检索，优化指标内容检索
        :param query: 查询文本（未用，仅为接口兼容）
        :param query_vector: 查询向量
        :param top_k: 返回最相似的文档数量
        :return: 检索到的文档列表，每个包含content、embedding、metadata
        """
        try:
            # 直接使用固定的候选数量，避免调用 count() 导致卡死
            candidate_count = max(top_k * 10, 50)
            print(f"  - 候选数量: {candidate_count}")
            
            print(f"  - 开始调用 collection.query...")
            
            # 添加超时保护
            try:
                with timeout(30):  # 30秒超时
                    results = self.collection.query(
                        query_embeddings=[query_vector],
                        n_results=candidate_count,
                    )
            except TimeoutError:
                print(f"  - ⚠️ collection.query 超时，尝试重新初始化...")
                self._reinit_client()
                # 重试一次
                results = self.collection.query(
                    query_embeddings=[query_vector],
                    n_results=candidate_count,
                )
            
            print(f"  - collection.query 完成，返回 {len(results['ids'][0])} 个结果")
            
            indicator_docs = []  # 指标文档
            general_docs = []    # 通用文档
            
            # 按chunk_type分类文档
            for i in range(len(results["ids"][0])):
                # 恢复metadata中的列表类型数据
                metadata = self._restore_metadata(results["metadatas"][0][i])
                doc = {
                    "content": results["documents"][0][i],
                    "metadata": metadata,
                    "distance": results["distances"][0][i],  # 可选：加上距离，便于后续排序或调试
                    "id": results["ids"][0][i]
                }
                
                # 根据chunk_type分类
                if metadata.get("chunk_type") == "indicator_complete":
                    indicator_docs.append(doc)
                else:
                    general_docs.append(doc)
            
            # 如果指标文档数量不足，降低筛选标准
            if len(indicator_docs) < top_k * 0.3:  # 如果指标文档少于30%
                # 尝试通过其他元数据识别指标内容
                for doc in general_docs[:]:
                    metadata = doc["metadata"]
                    # 通过标题或其他特征识别潜在的指标内容
                    indicator_title = metadata.get("indicator_title", "")
                    if ("指标" in indicator_title or 
                        "体检依据" in doc["content"] or 
                        "体检内容" in doc["content"] or
                        "指标解释" in doc["content"]):
                        # 将这些文档也视为指标文档
                        indicator_docs.append(doc)
                        general_docs.remove(doc)
            
            # 按距离排序（距离越小越相似）
            indicator_docs.sort(key=lambda x: x["distance"])
            general_docs.sort(key=lambda x: x["distance"])
            
            # 优先返回指标文档
            if len(indicator_docs) >= top_k:
                # 如果指标文档足够，优先返回指标文档
                final_docs = indicator_docs[:top_k]
            else:
                # 如果指标文档不足，全部返回并补充通用文档
                final_docs = indicator_docs[:]
                remaining_count = top_k - len(indicator_docs)
                final_docs.extend(general_docs[:remaining_count])
            
            return final_docs
        except Exception as e:
            print(f"Chroma搜索时出错: {str(e)}")
            return []

    
    def _restore_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        恢复metadata中的复合类型数据
        :param metadata: 从Chroma检索到的metadata
        :return: 恢复后的metadata
        """
        restored = {}
        for key, value in metadata.items():
            if key == "keywords" and isinstance(value, str) and value:
                # 将逗号分隔的字符串恢复为列表
                restored[key] = [item.strip() for item in value.split(",") if item.strip()]
            elif key.endswith("_json") and isinstance(value, str):
                # 恢复JSON字符串为字典
                try:
                    import json
                    restored[key.replace("_json", "")] = json.loads(value)
                except:
                    restored[key] = value
            else:
                restored[key] = value
        return restored

    def delete_index(self):
        """
        删除当前Chroma集合（collection）
        """
        try:
            self.client.delete_collection(self.collection_name)
        except Exception as e:
            print(f"Chroma删除集合时出错: {str(e)}")

    def get_document_count(self) -> int:
        """
        获取当前集合中的文档数量
        :return: 文档数量
        """
        try:
            print("    - 调用 collection.count()...")
            
            # 添加超时保护（10秒）
            try:
                with timeout(10):
                    count = self.collection.count()
                    print(f"    - collection.count() 返回: {count}")
                    return count
            except TimeoutError as e:
                print(f"    - collection.count() 超时: {e}")
                # 超时后尝试重新初始化客户端
                print("    - 尝试重新初始化ChromaDB客户端...")
                self._reinit_client()
                # 再试一次
                count = self.collection.count()
                print(f"    - 重试后 collection.count() 返回: {count}")
                return count
                
        except Exception as e:
            print(f"Chroma获取文档数量时出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return 0
    
    def _reinit_client(self):
        """重新初始化ChromaDB客户端"""
        try:
            print("    - 关闭旧客户端...")
            
            # 根据模式重新创建客户端
            chroma_host = os.getenv("CHROMA_HOST", None)
            chroma_port = os.getenv("CHROMA_PORT", "8000")
            
            if chroma_host:
                self.client = chromadb.HttpClient(
                    host=chroma_host,
                    port=int(chroma_port)
                )
            else:
                self.client = chromadb.PersistentClient(path=self.persist_directory)
            
            self.collection = self._get_or_create_collection()
            print("    - ChromaDB客户端重新初始化成功")
        except Exception as e:
            print(f"    - 重新初始化失败: {e}")
            raise 