from flask import Flask, request, send_file
from bs4 import BeautifulSoup
import requests
from wordcloud import WordCloud
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import re
from collections import Counter
import uuid
import os
from celery import Celery
import redis

app = Flask(__name__)

# Configuración de Redis
redis_cache = redis.StrictRedis(host='localhost', port=6379, db=0)

# Configuración de Celery
app.config['CELERY_BROKER_URL'] = 'redis://localhost:6379/1'
app.config['CELERY_RESULT_BACKEND'] = 'redis://localhost:6379/1'
celery = Celery(app.name, broker=app.config['CELERY_BROKER_URL'])
celery.conf.update(app.config)

stopwords = set([
    "the", "is", "your", "you", "a", "see", "an", "and", "or", "but", "if", "of","in", "what", "at", "get", "it", "by", "for", "with", "about", "against", 
    "between", "into", "through", "during", "before", "after", "above", "below", "to", "from", "up", "down", 
    "in", "out", "on", "off", "over", "under", "again", "further", "then", "once", "here", "there", "when", 
    "where", "why", "how", "all", "any", "both", "each", "few", "more", "most", "other", "some", "such", 
    "no", "nor", "not", "only", "own", "same", "so", "than", "too", "very", "s", "t", "can", "will", "just", 
    "don", "should", "now"
])

save_path = r'/path/to/save/directory'  # Cambia esto a una ruta válida

def fetch_url(url):
    cached_content = redis_cache.get(url)
    if cached_content:
        print(f"La URL '{url}' está en caché, así que no será procesada")
        return cached_content.decode('utf-8')

    response = requests.get(url)
    
    if response.status_code == 200:
        redis_cache.set(url, response.text)
        return response.text
    else:
        print(f"Error al obtener la URL: {url}, Código de estado: {response.status_code}")
        return None

def generate_word_cloud(text, unique_filename):
    try:
        words = text.lower().split()
        filtered_words = [word for word in words if word not in stopwords]
        
        word_counts = Counter(filtered_words)
        
        wordcloud = WordCloud(width=800, height=400, background_color='white').generate_from_frequencies(word_counts)
        
        img_path = os.path.join(save_path, unique_filename)
        plt.figure(figsize=(10, 5))
        plt.imshow(wordcloud, interpolation='bilinear')
        plt.axis('off')
        plt.savefig(img_path)
        plt.close()
        print(f"Nube de palabras generada exitosamente")
        return img_path
    except Exception as e:
        print(f"Error generando la nube de palabras: {e}")
        return None

@app.route('/', methods=['POST'])
def handle_request():
    if request.method == 'POST':
        url = request.args.get('productUrl')
        print(f"URL recibida: {url}")

        if url:
            task = process_url_task.delay(url)
            return f"Tarea recibida. ID: {task.id}", 202
        else:
            print("No se proporcionó una URL")
            return "No se proporcionó una URL", 400
    else:
        print("Método no permitido")
        return "Método no permitido", 405

@celery.task
def process_url_task(url):
    print(f"Procesando URL: {url}")
    page_content = fetch_url(url)
    
    if page_content:
        soup = BeautifulSoup(page_content, 'html.parser')
        
        description = soup.find('div', {'id': 'productDescription'}) or \
                      soup.find('div', {'id': 'feature-bullets'}) or \
                      soup.find('div', {'id': 'aplus'}) or \
                      soup.find('div', {'id': 'detailBulletsWrapper_feature_div'})

        if description:
            description_text = description.get_text(strip=True)
            description_text = re.sub(r'\s+', ' ', description_text)
            unique_filename = f"wordcloud_{uuid.uuid4()}.png"
            img_path = generate_word_cloud(description_text, unique_filename)
            if img_path:
                return img_path
            else:
                print("Error generando la nube de palabras")
                return None
        else:
            print("Descripción del producto no encontrada")
            return None
    else:
        print("No se pudo obtener el contenido de la página")
        return None
    
if __name__ == "__main__":
    app.run(host='0.0.0.0', port=8080)
