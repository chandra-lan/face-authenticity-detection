import os
import json
import torch
import torch.nn as nn
from torchvision import models, transforms
from PIL import Image
from flask import Flask, render_template, request, redirect, url_for
from werkzeug.utils import secure_filename

app = Flask(__name__)


UPLOAD_FOLDER = os.path.join('static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
MODEL_PATH = os.path.join('model', 'efficientnetv2s_face_best.pth')
CONFIG_PATH = os.path.join('model', 'config.json')


with open(CONFIG_PATH, 'r') as f:
    config = json.load(f)
INPUT_SIZE  = config['input_size']    # 384
MEAN        = config['mean']
STD         = config['std']
CLASS_NAMES = ['Real Images', 'AI-Generated Images']

def load_model():
    weights = models.EfficientNet_V2_S_Weights.IMAGENET1K_V1
    model = models.efficientnet_v2_s(weights=weights)
    num_ftrs = model.classifier[1].in_features
    model.classifier[1] = nn.Linear(num_ftrs, 1)
    
    state_dict = torch.load(MODEL_PATH, map_location=DEVICE)
    model.load_state_dict(state_dict)
    model = model.to(DEVICE)
    model.eval()
    return model

model = load_model()
print(f"Model loaded on {DEVICE}")

# ======================= PREPROCESSING ======================= #
transform = transforms.Compose([
    transforms.Resize(INPUT_SIZE),
    transforms.CenterCrop(INPUT_SIZE),
    transforms.ToTensor(),
    transforms.Normalize(mean=MEAN, std=STD)
])

# ======================= FUNGSI BANTUAN ======================= #
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def predict_image(image_path):
    image = Image.open(image_path).convert('RGB')
    input_tensor = transform(image).unsqueeze(0).to(DEVICE)
    
    with torch.no_grad():
        output = model(input_tensor)
        prob = torch.sigmoid(output).item()
    
    # prob < 0.5  → class 0 → 'Real Images'
    # prob >= 0.5 → class 1 → 'AI-Generated Images'
    predicted_class = 1 if prob >= 0.5 else 0
    confidence = prob if predicted_class == 1 else (1 - prob)
    
    label = CLASS_NAMES[predicted_class]
    return label, confidence, prob

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/predict', methods=['POST'])
def predict():
    if 'file' not in request.files:
        return redirect(request.url)
    
    file = request.files['file']
    if file.filename == '':
        return redirect(request.url)
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        label, confidence, raw_prob = predict_image(filepath)
        conf_percent = confidence * 100
        
        return render_template('result.html', 
                               filename=filename,
                               label=label,
                               confidence=conf_percent,
                               confidence_str=f"{conf_percent:.2f}",
                               raw_prob=f"{raw_prob:.4f}")
    
    return "Format file tidak didukung. Gunakan JPG, JPEG, atau PNG.", 400

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)