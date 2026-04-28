import os
from datetime import datetime
from flask import current_app
from jinja2 import Environment, FileSystemLoader

class ContractGenerator:
    @staticmethod
    def generate_contract_no():
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        import random
        random_suffix = ''.join(random.choices('0123456789', k=4))
        return f"HT{timestamp}{random_suffix}"
    
    @staticmethod
    def render_contract_template(template_name, context):
        template_path = current_app.config.get('CONTRACT_TEMPLATE_PATH', 'templates/contracts')
        
        if not os.path.exists(template_path):
            os.makedirs(template_path, exist_ok=True)
        
        env = Environment(loader=FileSystemLoader(template_path))
        
        try:
            template = env.get_template(f"{template_name}.html")
        except:
            template = env.from_string(ContractGenerator._get_default_template())
        
        return template.render(**context)
    
    @staticmethod
    def _get_default_template():
        return """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>房屋租赁合同</title>
    <style>
        body { font-family: 'SimHei', sans-serif; padding: 40px; }
        .title { text-align: center; font-size: 24px; font-weight: bold; margin-bottom: 30px; }
        .contract-no { text-align: center; margin-bottom: 20px; color: #666; }
        .section { margin-bottom: 20px; }
        .section-title { font-size: 18px; font-weight: bold; margin-bottom: 10px; }
        .content { line-height: 1.8; text-indent: 2em; }
        .signature-area { margin-top: 60px; display: flex; justify-content: space-between; }
        .signature-box { text-align: center; }
    </style>
</head>
<body>
    <div class="title">房屋租赁合同</div>
    <div class="contract-no">合同编号：{{ contract_no }}</div>
    
    <div class="section">
        <div class="section-title">第一条 当事人信息</div>
        <div class="content">
            出租人（甲方）：{{ landlord_name }}<br>
            身份证号：{{ landlord_id_card }}<br>
            联系电话：{{ landlord_phone }}<br><br>
            承租人（乙方）：{{ tenant_name }}<br>
            身份证号：{{ tenant_id_card }}<br>
            联系电话：{{ tenant_phone }}
        </div>
    </div>
    
    <div class="section">
        <div class="section-title">第二条 房屋基本情况</div>
        <div class="content">
            房屋地址：{{ house_address }}<br>
            房屋面积：{{ house_area }}平方米<br>
            房屋户型：{{ house_rooms }}室{{ house_bathrooms }}卫
        </div>
    </div>
    
    <div class="section">
        <div class="section-title">第三条 租赁期限</div>
        <div class="content">
            租赁期限自{{ start_date }}起至{{ end_date }}止。
        </div>
    </div>
    
    <div class="section">
        <div class="section-title">第四条 租金及支付方式</div>
        <div class="content">
            月租金：人民币{{ rent_amount }}元整（¥{{ rent_amount }}）<br>
            押金：人民币{{ deposit_amount }}元整（¥{{ deposit_amount }}）<br>
            支付方式：{{ payment_cycle }}支付
        </div>
    </div>
    
    {% if special_terms %}
    <div class="section">
        <div class="section-title">第五条 其他约定</div>
        <div class="content">
            {{ special_terms }}
        </div>
    </div>
    {% endif %}
    
    <div class="signature-area">
        <div class="signature-box">
            <div>甲方（出租人）签字：</div>
            <div style="margin-top: 40px; border-bottom: 1px solid #000; width: 150px;"></div>
            <div>日期：{{ sign_date }}</div>
        </div>
        <div class="signature-box">
            <div>乙方（承租人）签字：</div>
            <div style="margin-top: 40px; border-bottom: 1px solid #000; width: 150px;"></div>
            <div>日期：{{ sign_date }}</div>
        </div>
    </div>
</body>
</html>
"""
    
    @staticmethod
    def html_to_pdf(html_content, output_path):
        try:
            import pdfkit
            pdfkit.from_string(html_content, output_path)
            return True
        except ImportError:
            print("pdfkit not installed, skipping PDF generation")
            return False
        except Exception as e:
            print(f"PDF generation error: {e}")
            return False
