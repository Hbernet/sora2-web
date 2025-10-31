import os
import streamlit as st
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI
import time
from PIL import Image
import io

# 加载环境变量
# 使用 dotenv_values 可以更明确地加载 .env 文件
env_path = Path(".env")
if env_path.exists():
    load_dotenv(env_path)
else:
    # 如果 .env 文件不存在，尝试从当前目录加载
    load_dotenv()

# 获取API密钥
API_KEY = os.getenv("API_KEY", "")

# 初始化OpenAI客户端
openai_client = None
if API_KEY:
    # 如果有自定义的API基础URL，可以在这里设置
    api_base_url = os.getenv("API_BASE_URL", None)
    if api_base_url:
        openai_client = OpenAI(api_key=API_KEY, base_url=api_base_url)
    else:
        openai_client = OpenAI(api_key=API_KEY)

# 创建必要的目录
os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 页面配置
st.set_page_config(
    page_title="Sora 2 AI Video Generator",
    page_icon="🎬",
    layout="centered"
)

# 自定义CSS样式
st.markdown("""
<style>
    .main-title {
        font-size: 2.5rem;
        font-weight: bold;
        text-align: center;
        margin-bottom: 2rem;
        color: #1f77b4;
    }
    .stButton>button {
        width: 100%;
        height: 3rem;
        font-size: 1.1rem;
        font-weight: bold;
    }
    .mode-button {
        padding: 0.75rem 1.5rem;
        margin: 0.5rem;
        border-radius: 0.5rem;
        border: 2px solid;
        cursor: pointer;
    }
</style>
""", unsafe_allow_html=True)

# 标题
st.markdown('<h1 class="main-title">🎬 Sora 2 AI Video Generator</h1>', unsafe_allow_html=True)

# 初始化session state
if 'mode' not in st.session_state:
    st.session_state.mode = 'text_to_video'
if 'generated_video' not in st.session_state:
    st.session_state.generated_video = None
if 'video_path' not in st.session_state:
    st.session_state.video_path = None

# 功能切换按钮
col1, col2 = st.columns(2)

with col1:
    if st.button("📝 Text to Video", use_container_width=True, 
                 type="primary" if st.session_state.mode == 'text_to_video' else "secondary"):
        st.session_state.mode = 'text_to_video'
        st.session_state.generated_video = None
        st.rerun()

with col2:
    if st.button("🖼️ Image to Video", use_container_width=True,
                 type="primary" if st.session_state.mode == 'image_to_video' else "secondary"):
        st.session_state.mode = 'image_to_video'
        st.session_state.generated_video = None
        st.rerun()

st.divider()

# Sora API调用函数
def call_sora_api(prompt, duration=10, resolution="1280x720", image_path=None):
    """
    调用Sora 2 API生成视频
    
    Args:
        prompt: 文本提示
        duration: 视频时长（秒）
        resolution: 视频分辨率 (格式: "宽度x高度")
        image_path: 图片路径（用于Image to Video）
    
    Returns:
        video_path: 生成的视频本地路径
    """
    if not API_KEY or not openai_client:
        st.error("❌ 请先配置API_KEY环境变量！")
        return None
    
    try:
        # 解析分辨率
        width, height = resolution.split("x") if "x" in resolution else (1280, 720)
        
        # 构建请求参数
        create_params = {
            "model": "sora-2",
            "prompt": prompt,
        }
        
        # 如果有图片，添加图片参数（根据实际API文档调整）
        # 注意：根据OpenAI SDK，图片可能需要作为文件对象传递
        # 如果API不支持图片参数，可能需要移除这部分代码
        image_file = None
        if image_path and os.path.exists(image_path):
            image_file = open(image_path, "rb")
            create_params["image"] = image_file
        
        # 创建视频生成任务
        status_placeholder = st.empty()
        progress_placeholder = st.empty()
        
        status_placeholder.info("🎬 正在启动视频生成任务...")
        
        video = openai_client.videos.create(**create_params)
        
        status_placeholder.info(f"✅ 视频生成任务已创建: {video.id}")
        
        # 轮询视频状态直到完成
        progress = getattr(video, "progress", 0)
        bar_length = 30
        
        while video.status in ("in_progress", "queued"):
            # 刷新状态
            video = openai_client.videos.retrieve(video.id)
            progress = getattr(video, "progress", 0)
            
            # 更新进度条
            filled_length = int((progress / 100) * bar_length)
            bar = "=" * filled_length + "-" * (bar_length - filled_length)
            status_text = "⏳ 排队中" if video.status == "queued" else "🔄 处理中"
            
            progress_placeholder.progress(progress / 100.0)
            status_placeholder.info(f"{status_text}: [{bar}] {progress:.1f}%")
            
            # 如果完成，跳出循环
            if video.status not in ("in_progress", "queued"):
                break
            
            time.sleep(2)
        
        # 清除进度显示
        progress_placeholder.empty()
        
        # 检查是否失败
        if video.status == "failed":
            error_message = getattr(
                getattr(video, "error", None), "message", "视频生成失败"
            )
            status_placeholder.error(f"❌ {error_message}")
            # 关闭图片文件（如果打开了）
            if image_file:
                image_file.close()
            return None
        
        # 视频生成成功，下载视频
        if video.status == "completed":
            status_placeholder.info("📥 正在下载视频内容...")
            
            # 下载视频内容
            content = openai_client.videos.download_content(video.id, variant="video")
            
            # 保存到本地文件
            output_path = Path("output") / f"video_{int(time.time())}.mp4"
            content.write_to_file(str(output_path))
            
            status_placeholder.success(f"✅ 视频已保存到: {output_path}")
            
            # 关闭图片文件（如果打开了）
            if image_file:
                image_file.close()
            
            return str(output_path)
        else:
            status_placeholder.warning(f"⚠️ 未知状态: {video.status}")
            # 关闭图片文件（如果打开了）
            if image_file:
                image_file.close()
            return None
            
    except Exception as e:
        st.error(f"❌ 发生错误: {str(e)}")
        import traceback
        st.code(traceback.format_exc())
        # 确保关闭图片文件（如果打开了）
        if 'image_file' in locals() and image_file:
            image_file.close()
        return None

# Text to Video 功能
if st.session_state.mode == 'text_to_video':
    st.subheader("📝 Text to Video")
    
    prompt = st.text_area(
        "Prompt",
        placeholder="Describe what should happen in the video...",
        height=150,
        help="详细描述您想要生成的视频内容"
    )
    
    col1, col2 = st.columns(2)
    
    with col1:
        duration = st.number_input(
            "Duration (seconds)",
            min_value=1,
            max_value=60,
            value=10,
            step=1,
            help="视频时长（秒）"
        )
    
    with col2:
        resolution = st.text_input(
            "Resolution (e.g. 1280x720)",
            value="1280x720",
            help="视频分辨率，格式：宽度x高度"
        )
    
    if st.button("🎬 Generate Video", type="primary", use_container_width=True):
        if not prompt.strip():
            st.warning("⚠️ 请输入视频描述！")
        elif not API_KEY:
            st.error("❌ 请先在.env文件中配置API_KEY！")
        else:
            video_path = call_sora_api(prompt, duration, resolution)
            if video_path:
                st.session_state.generated_video = video_path
                st.session_state.video_path = video_path
                st.success("✅ 视频生成成功！")
    
    # 显示生成的视频
    if st.session_state.generated_video and os.path.exists(st.session_state.generated_video):
        st.video(st.session_state.generated_video)
        with open(st.session_state.generated_video, "rb") as video_file:
            st.download_button(
                "📥 Download Video",
                data=video_file,
                file_name=f"video_{int(time.time())}.mp4",
                mime="video/mp4",
                use_container_width=True
            )

# Image to Video 功能
else:
    st.subheader("🖼️ Image to Video")
    
    uploaded_image = st.file_uploader(
        "Upload Image",
        type=["png", "jpg", "jpeg"],
        help="上传一张图片作为视频的基础"
    )
    
    if uploaded_image:
        # 显示上传的图片
        image = Image.open(uploaded_image)
        st.image(image, caption="上传的图片", use_container_width=True)
        
        # 保存图片
        input_path = Path("input") / uploaded_image.name
        image.save(input_path)
        
        prompt = st.text_area(
            "Prompt",
            placeholder="Describe what should happen in the video based on this image...",
            height=150,
            help="描述基于这张图片的视频内容"
        )
        
        col1, col2 = st.columns(2)
        
        with col1:
            duration = st.number_input(
                "Duration (seconds)",
                min_value=1,
                max_value=60,
                value=10,
                step=1,
                help="视频时长（秒）"
            )
        
        with col2:
            resolution = st.text_input(
                "Resolution (e.g. 1280x720)",
                value="1280x720",
                help="视频分辨率，格式：宽度x高度"
            )
        
        if st.button("🎬 Generate Video", type="primary", use_container_width=True):
            if not prompt.strip():
                st.warning("⚠️ 请输入视频描述！")
            elif not API_KEY:
                st.error("❌ 请先在.env文件中配置API_KEY！")
            else:
                video_path = call_sora_api(prompt, duration, resolution, str(input_path))
                if video_path:
                    st.session_state.generated_video = video_path
                    st.session_state.video_path = video_path
                    st.success("✅ 视频生成成功！")
        
        # 显示生成的视频
        if st.session_state.generated_video and os.path.exists(st.session_state.generated_video):
            st.video(st.session_state.generated_video)
            with open(st.session_state.generated_video, "rb") as video_file:
                st.download_button(
                    "📥 Download Video",
                    data=video_file,
                    file_name=f"video_{int(time.time())}.mp4",
                    mime="video/mp4",
                    use_container_width=True
                )

# 侧边栏：API配置和说明
with st.sidebar:
    st.header("⚙️ 配置")
    
    if not API_KEY:
        st.warning("⚠️ API密钥未配置")
        st.info("请在项目根目录创建.env文件，并添加：\n```\nAPI_KEY=your_api_key_here\n```")
    else:
        st.success("✅ API密钥已配置")
        # 显示API密钥的前几位和后几位（隐藏中间部分）
        masked_key = API_KEY[:8] + "..." + API_KEY[-4:] if len(API_KEY) > 12 else "***"
        st.caption(f"API Key: {masked_key}")
    
    st.divider()
    
    st.header("📖 使用说明")
    st.markdown("""
    **Text to Video:**
    1. 输入视频描述
    2. 设置时长和分辨率
    3. 点击生成视频
    
    **Image to Video:**
    1. 上传一张图片
    2. 输入视频描述
    3. 设置时长和分辨率
    4. 点击生成视频
    """)
    
    st.divider()
    
    st.header("🔗 相关链接")
    st.markdown("""
    - [Sora API 文档](https://platform.openai.com/docs)
    - [获取API密钥](https://platform.openai.com/api-keys)
    """)
