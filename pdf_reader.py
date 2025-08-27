import pandas as pd
import re
from pathlib import Path
import pdfplumber
import io
import streamlit as st
import requests
import json
import base64
import concurrent.futures
import threading
from PIL import Image
import time

# ตั้งค่าหน้าเว็บให้สวยๆ ด้วย Streamlit
st.set_page_config(
    page_title="PDF Extractor by แบงก์จูเนียร์ (Gemini Enhanced)",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded",
)

def test_gemini_api(api_key):
    """ทดสอบว่า API Key ใช้งานได้หรือไม่"""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
        headers = {
            'Content-Type': 'application/json',
            'X-goog-api-key': api_key
        }
        data = {
            "contents": [{"parts": [{"text": "Hello"}]}]
        }
        response = requests.post(url, headers=headers, json=data, timeout=10)
        return response.status_code == 200
    except:
        return False

# Sidebar สำหรับ API Key
with st.sidebar:
    st.header("🔑 การตั้งค่า API")
    gemini_api_key = st.text_input(
        "Gemini API Key",
        value="AIzaSyBJVIfAHNr78oCcFE-p6m-v6zmKwx6RnOI",
        type="password",
        help="ใส่ Gemini API Key ของคุณที่นี่"
    )
    
    st.header("⚙️ ตัวเลือกการประมวลผล")
    use_ai = st.checkbox("🤖 ใช้ Gemini AI เพื่อความแม่นยำสูงสุด", value=True)
    max_workers = st.slider("จำนวน Thread ที่ใช้", min_value=1, max_value=8, value=4, help="เพิ่มความเร็วในการประมวลผล")
    
    if st.button("🧪 ทดสอบ API Key"):
        if test_gemini_api(gemini_api_key):
            st.success("✅ API Key ใช้งานได้!")
        else:
            st.error("❌ API Key ไม่ถูกต้อง")

# Title และ Header แบบ Gen Z
st.title("🚀 PDF Extractor V2.0 (Gemini AI Enhanced)")
st.caption("by แบงก์จูเนียร์ - Powered by Gemini 2.0 Flash")

st.markdown(
    """
    ### 🌟 ฟีเจอร์ใหม่!
    - 🤖 **Gemini AI Integration**: ใช้ AI ในการอ่านข้อมูลให้แม่นยำยิ่งขึ้น
    - ⚡ **Multi-threading**: ประมวลผลหลายไฟล์พร้อมกัน เร็วกว่าเดิมหลายเท่า
    - 📊 **Real-time Progress**: ติดตามความคืบหน้าแบบเรียลไทม์
    - 🎯 **Smart Detection**: ตรวจจับรหัสอ้างอิงและ Shopee Order ได้แม่นยำขึ้น
    """
)

# Uploader สำหรับไฟล์ PDF
uploaded_files = st.file_uploader(
    "📂 **เลือกไฟล์ PDF (รองรับหลายไฟล์พร้อมกัน)**", 
    type="pdf", 
    accept_multiple_files=True,
    help="สามารถเลือกได้สูงสุด 20 ไฟล์ในครั้งเดียว"
)

def extract_with_gemini(text_content, api_key):
    """ใช้ Gemini AI ในการสกัดข้อมูล"""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
        headers = {
            'Content-Type': 'application/json',
            'X-goog-api-key': api_key
        }
        
        prompt = f"""
        วิเคราะห์ข้อความต่อไปนี้และหาข้อมูล:
        1. รหัส Shopee Order No. (รูปแบบ: ตัวอักษรและตัวเลขผสมกัน เช่น 240ABC123456)
        2. รหัสอ้างอิง (รูปแบบ: ตัวอักษรและตัวเลข 4 ตัว เช่น A1B2, 3C4D)
        
        ข้อความ:
        {text_content[:4000]}  # จำกัดความยาวเพื่อไม่ให้เกิน token limit
        
        ตอบเป็น JSON format:
        {{
            "shopee_order": "รหัสที่พบ หรือ null ถ้าไม่พบ",
            "ref_codes": ["รหัสอ้างอิง1", "รหัสอ้างอิง2"] หรือ [] ถ้าไม่พบ
        }}
        """
        
        data = {
            "contents": [{
                "parts": [{
                    "text": prompt
                }]
            }],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 1000
            }
        }
        
        response = requests.post(url, headers=headers, json=data, timeout=30)
        
        if response.status_code == 200:
            result = response.json()
            content = result['candidates'][0]['content']['parts'][0]['text']
            
            # พยายาม parse JSON response
            try:
                # ลบ markdown code block ถ้ามี
                content = content.strip()
                if content.startswith('```json'):
                    content = content[7:]
                if content.endswith('```'):
                    content = content[:-3]
                content = content.strip()
                
                parsed_result = json.loads(content)
                return parsed_result
            except json.JSONDecodeError:
                # ถ้า parse ไม่ได้ ใช้ regex fallback
                return None
                
        return None
    except Exception as e:
        st.error(f"Gemini API Error: {str(e)}")
        return None

def extract_from_single_pdf(file_info):
    """ฟังก์ชันสำหรับประมวลผลไฟล์เดียว (สำหรับ multithreading)"""
    file, use_ai_flag, api_key = file_info
    
    extracted_data = []
    shopee_order_pattern = re.compile(r"Shopee Order No\.?\s*:?\s*([A-Z0-9]+)", re.IGNORECASE)
    ref_code_pattern = re.compile(r'\b((?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9]{4})\b')
    
    try:
        with pdfplumber.open(file) as pdf:
            for page_num, page in enumerate(pdf.pages):
                # ใช้ bounding box เพื่อโฟกัสบริเวณที่มีข้อมูลสำคัญ
                page_width = page.width
                page_height = page.height
                bounding_box = (page_width * 0.5, 0, page_width, page_height * 0.4)
                region_of_interest = page.crop(bounding_box)
                text_in_region = region_of_interest.extract_text()
                
                full_page_text = page.extract_text()
                
                # ตัวแปรเก็บผลลัพธ์
                shopee_order_no = "ไม่พบ"
                ref_codes = []
                
                # ใช้ Gemini AI หรือ Regex
                if use_ai_flag and api_key and full_page_text:
                    ai_result = extract_with_gemini(full_page_text, api_key)
                    if ai_result:
                        shopee_order_no = ai_result.get('shopee_order', 'ไม่พบ') or 'ไม่พบ'
                        ref_codes = ai_result.get('ref_codes', []) or []
                
                # Fallback ด้วย regex หาก AI ไม่ได้ผล
                if shopee_order_no == "ไม่พบ" or not ref_codes:
                    # หา Shopee Order No
                    if full_page_text:
                        match = shopee_order_pattern.search(full_page_text)
                        if match and shopee_order_no == "ไม่พบ":
                            shopee_order_no = match.group(1)
                    
                    # หา ref codes
                    if text_in_region and not ref_codes:
                        found_codes = ref_code_pattern.findall(text_in_region)
                        if found_codes:
                            ref_codes.extend(found_codes)

                # เก็บข้อมูลถ้าพบอย่างน้อย 1 อย่าง
                if ref_codes or shopee_order_no != "ไม่พบ":
                    data_entry = {
                        'ไฟล์ต้นทาง': file.name,
                        'หน้า': page_num + 1,
                        'รหัสอ้างอิง': ', '.join(list(set(ref_codes))) if ref_codes else "ไม่พบ",
                        'Shopee Order No': shopee_order_no,
                        'วิธีการสกัด': 'Gemini AI' if use_ai_flag and api_key else 'Regex'
                    }
                    extracted_data.append(data_entry)
                    
    except Exception as e:
        return {'error': f"Error processing {file.name}: {str(e)}", 'data': []}
    
    return {'data': extracted_data, 'filename': file.name}

@st.cache_data
def extract_text_from_pdfs_parallel(files, use_ai_flag, api_key, max_workers):
    """ฟังก์ชันหลักสำหรับประมวลผลหลายไฟล์แบบ parallel"""
    if not files:
        return []

    all_extracted_data = []
    
    # เตรียมข้อมูลสำหรับ multithreading
    file_info_list = [(file, use_ai_flag, api_key) for file in files]
    
    # สร้าง progress tracking
    progress_bar = st.progress(0)
    status_text = st.empty()
    processed_files = 0
    
    # ใช้ ThreadPoolExecutor สำหรับ parallel processing
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_file = {executor.submit(extract_from_single_pdf, file_info): file_info[0] 
                         for file_info in file_info_list}
        
        # Collect results as they complete
        for future in concurrent.futures.as_completed(future_to_file):
            file = future_to_file[future]
            try:
                result = future.result()
                if 'error' in result:
                    st.error(f"❌ {result['error']}")
                else:
                    all_extracted_data.extend(result['data'])
                    if result['data']:
                        st.success(f"✅ ประมวลผล {result['filename']} เสร็จแล้ว - พบข้อมูล {len(result['data'])} รายการ")
            except Exception as exc:
                st.error(f"❌ เกิดข้อผิดพลาดกับไฟล์ {file.name}: {exc}")
            
            # Update progress
            processed_files += 1
            progress_bar.progress(processed_files / len(files))
            status_text.text(f"กำลังประมวลผล... {processed_files}/{len(files)} ไฟล์")
    
    progress_bar.empty()
    status_text.empty()
    return all_extracted_data

# Logic การแสดงผลหลัก
if uploaded_files:
    st.info(f"📁 เลือกไฟล์แล้ว {len(uploaded_files)} ไฟล์")
    
    # แสดงรายชื่อไฟล์
    with st.expander("📋 รายชื่อไฟล์ที่เลือก"):
        for i, file in enumerate(uploaded_files, 1):
            st.write(f"{i}. {file.name} ({file.size:,} bytes)")
    
    if st.button("🚀 เริ่มดึงข้อมูลจากทุกไฟล์!", type="primary"):
        start_time = time.time()
        
        with st.spinner("⏳ กำลังประมวลผลแบบ parallel... รอสักครู่นะ"):
            data = extract_text_from_pdfs_parallel(
                uploaded_files, 
                use_ai, 
                gemini_api_key if use_ai else None, 
                max_workers
            )
            
        end_time = time.time()
        processing_time = end_time - start_time
        
        if data:
            st.balloons()
            st.success(f"🎉 สำเร็จแล้วจ้า! เจอข้อมูลทั้งหมด **{len(data)}** รายการ ใช้เวลา **{processing_time:.2f}** วินาที")
            
            df = pd.DataFrame(data)
            
            # แสดงสถิติ
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("📊 จำนวนรายการ", len(df))
            with col2:
                shopee_found = len(df[df['Shopee Order No'] != 'ไม่พบ'])
                st.metric("🛒 Shopee Orders", shopee_found)
            with col3:
                ref_found = len(df[df['รหัสอ้างอิง'] != 'ไม่พบ'])
                st.metric("🔢 รหัสอ้างอิง", ref_found)
            with col4:
                unique_files = df['ไฟล์ต้นทาง'].nunique()
                st.metric("📄 ไฟล์ที่ประมวลผล", unique_files)
            
            st.subheader("📈 ตัวอย่างข้อมูลที่ดึงมาได้")
            
            # Filter options
            col1, col2 = st.columns(2)
            with col1:
                file_filter = st.selectbox("กรองตามไฟล์", ["ทั้งหมด"] + list(df['ไฟล์ต้นทาง'].unique()))
            with col2:
                method_filter = st.selectbox("กรองตามวิธีการสกัด", ["ทั้งหมด"] + list(df['วิธีการสกัด'].unique()))
            
            # Apply filters
            filtered_df = df.copy()
            if file_filter != "ทั้งหมด":
                filtered_df = filtered_df[filtered_df['ไฟล์ต้นทาง'] == file_filter]
            if method_filter != "ทั้งหมด":
                filtered_df = filtered_df[filtered_df['วิธีการสกัด'] == method_filter]
            
            # แสดงข้อมูลในรูปแบบตารางที่สวยงาม
            st.dataframe(
                filtered_df, 
                use_container_width=True,
                column_config={
                    "ไฟล์ต้นทาง": st.column_config.TextColumn("ไฟล์ต้นทาง", width="medium"),
                    "หน้า": st.column_config.NumberColumn("หน้า", width="small"),
                    "รหัสอ้างอิง": st.column_config.TextColumn("รหัสอ้างอิง", width="medium"),
                    "Shopee Order No": st.column_config.TextColumn("Shopee Order No", width="large"),
                    "วิธีการสกัด": st.column_config.TextColumn("วิธีการสกัด", width="small")
                }
            )
            
            # ปุ่มสำหรับดาวน์โหลดไฟล์ Excel
            excel_buffer = io.BytesIO()
            with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
                df.to_excel(writer, index=False, sheet_name='Extracted_Data')
                
                # สร้าง summary sheet
                summary_data = {
                    'สถิติ': ['จำนวนรายการทั้งหมด', 'จำนวน Shopee Orders', 'จำนวนรหัสอ้างอิง', 'จำนวนไฟล์', 'เวลาที่ใช้ (วินาที)'],
                    'ค่า': [len(df), shopee_found, ref_found, unique_files, f"{processing_time:.2f}"]
                }
                summary_df = pd.DataFrame(summary_data)
                summary_df.to_excel(writer, index=False, sheet_name='Summary')
            
            col1, col2 = st.columns(2)
            with col1:
                st.download_button(
                    label="📥 **โหลดเป็นไฟล์ Excel**",
                    data=excel_buffer.getvalue(),
                    file_name=f"shopee_data_{int(time.time())}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            with col2:
                csv_data = df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="📄 **โหลดเป็นไฟล์ CSV**",
                    data=csv_data,
                    file_name=f"shopee_data_{int(time.time())}.csv",
                    mime="text/csv",
                )
                
        else:
            st.warning("🥲 ไม่เจอข้อมูลที่ต้องการเลยในไฟล์ที่เลือก")
            st.info("💡 **คำแนะนำ**: ลองเปิดใช้งาน Gemini AI หรือปรับค่า API Key ใหม่")

# Footer
st.markdown("---")
st.markdown(
    """
    <div style='text-align: center; color: #666;'>
        <p>🚀 Enhanced PDF Extractor V2.0 | Powered by Gemini 2.0 Flash</p>
        <p>Made with ❤️ by แบงก์จูเนียร์</p>
    </div>
    """, 
    unsafe_allow_html=True
)