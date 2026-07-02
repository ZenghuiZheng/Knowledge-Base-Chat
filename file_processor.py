import os
from langchain_community.document_loaders import (
    PyMuPDFLoader,
    TextLoader,
    UnstructuredWordDocumentLoader,
    UnstructuredMarkdownLoader,
    CSVLoader,
    UnstructuredHTMLLoader,
    UnstructuredPowerPointLoader,
    UnstructuredExcelLoader
)
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import HuggingFaceEmbeddings#已经停用
#from langchain_huggingface import HuggingFaceEmbeddings
from transformers import AutoModel, AutoTokenizer
from pathlib import Path
# --- 全局配置 ---
FAISS_PATH = "faiss_index"

# EMBED_MODEL_PATH =  "./BAAI/bge-large-zh-v1.5"


#这里不能通过transformers加载本地模型，因为后面调用了langchain_community嵌入模型写好的读取文件方法不然会报错
# EMBED_MODEL_NAME = AutoModel.from_pretrained(EMBED_MODEL_PATH )
# Tokenizer = AutoTokenizer.from_pretrained(EMBED_MODEL_PATH)
#embed_model=EMBED_MODEL_NAME.eval()#加载模型

# --- 初始化嵌入模型 ---
embed_model = HuggingFaceEmbeddings(
    model_name="BAAI/bge-large-zh-v1.5" ,
    model_kwargs={"device": "cpu"
                  },
    encode_kwargs={"normalize_embeddings": True}
)


#print("--- INFO: 成功加载本地嵌入模型 ---")

# 定义支持的文件加载器
DOCUMENT_LOADERS = {
    ".pdf": PyMuPDFLoader,
    ".txt": TextLoader,
    ".md": UnstructuredMarkdownLoader,
    ".docx": UnstructuredWordDocumentLoader,
    ".doc": UnstructuredWordDocumentLoader,
    ".csv": CSVLoader,
    ".html": UnstructuredHTMLLoader,
    ".htm": UnstructuredHTMLLoader,
    ".pptx": UnstructuredPowerPointLoader,
    ".ppt": UnstructuredPowerPointLoader,
    ".xlsx": UnstructuredExcelLoader,
    ".xls": UnstructuredExcelLoader,
}

# 加载或创建FAISS索引
def initialize_vectorstore():
    """初始化或加载FAISS向量存储"""
    global vectorstore
    if os.path.exists(FAISS_PATH):
        try:
            vectorstore = FAISS.load_local(FAISS_PATH, embed_model, allow_dangerous_deserialization=True)
            #allow_dangerous_deserialization是什么意思？
            print(f"---INFO: 成功加载现有FAISS索引: {FAISS_PATH} ---")
        except Exception as e:
            print(f"---WARNING: 加载FAISS索引失败: {e}，创建新索引 ---")
            # 创建一个空的索引
            dummy_texts = ["初始化文档"]
            dummy_embeddings = embed_model.embed_documents(dummy_texts)
            vectorstore = FAISS.from_embeddings(list(zip(dummy_texts, dummy_embeddings)), embed_model)
            vectorstore.save_local(FAISS_PATH)
    else:
        # 创建一个空的索引
        print("---INFO: 创建新的FAISS索引 ---")
        dummy_texts = ["初始化文档"]
        dummy_embeddings = embed_model.embed_documents(dummy_texts)
        vectorstore = FAISS.from_embeddings(list(zip(dummy_texts, dummy_embeddings)), embed_model)
        vectorstore.save_local(FAISS_PATH)

# 初始化向量存储
vectorstore = None
initialize_vectorstore()#返回的是vectorstore

def get_vectorstore():
    """获取全局的vectorstore实例"""
    return vectorstore

def process_uploaded_file(filepath: str):
    """
    根据文件类型加载文件，切分并添加到FAISS索引中。
    支持多种文件格式。
    """
    global vectorstore

    file_extension = os.path.splitext(filepath)[1].lower()  #提取文件扩展名的方法
    '''
    os.path.splitext(filepath) 是Python标准库中的一个函数，用于将文件路径分割为文件名部分和扩展名部分。
    返回值结构
    该函数返回一个元组 (tuple)，包含两个元素：
    [0]：文件路径去掉扩展名的部分
    [1]：文件扩展名部分（包含点号）
    '''
    loader_class = DOCUMENT_LOADERS.get(file_extension)

    if not loader_class:
        raise ValueError(f"不支持的文件类型: {file_extension}。支持的类型: {list(DOCUMENT_LOADERS.keys())}")

    print(f"---INFO: 使用 {loader_class.__name__} 加载文件: {filepath} ---")

    try:
        # 特殊处理CSV文件
        if file_extension == ".csv":
            loader = loader_class(filepath, encoding='utf-8')
        else:
            loader = loader_class(filepath)

        documents = loader.load()#上传数据

        if not documents:
            raise ValueError(f"文件 {filepath} 没有加载到任何内容")

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=100,
            separators=["\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""]
        ) #切割数据
        split_docs = text_splitter.split_documents(documents)

        print(f"---INFO: 文件被切分为 {len(split_docs)} 个片段，正在添加到向量库... ---")

        if vectorstore is None:
            initialize_vectorstore()

        vectorstore.add_documents(split_docs)#添加数据内容到向量库里
        vectorstore.save_local(FAISS_PATH)  # 持久化保存更新
        print("---INFO: 向量库更新并保存成功 ---")

        return f"成功处理文件 {os.path.basename(filepath)}，添加了 {len(split_docs)} 个文档片段"

    except Exception as e:
        import traceback
        error_msg = f"处理文件 {filepath} 时出错: {str(e)}\n{traceback.format_exc()}"
        print(f"---ERROR: {error_msg} ---")
        raise Exception(error_msg)



def get_supported_file_types():
    """返回支持的文件类型列表"""
    return list(DOCUMENT_LOADERS.keys())