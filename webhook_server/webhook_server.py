#!/usr/bin/env python3
"""
Production HTTP сервер для приема вебхуков от API Точки
"""
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import logging
import os
import requests
from urllib.parse import urlparse, parse_qs
import asyncio
import threading

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('/app/webhook.log')
    ]
)
logger = logging.getLogger("webhook_server")

def handle_webhook_data(webhook_data):
    """Обрабатывает данные вебхука от Точка API"""
    try:
        logger.info(f"Обработка вебхука: {webhook_data}")
        
        
        return {
            "status": "success",
            "message": "Webhook processed successfully",
            "data": webhook_data
        }
    except Exception as e:
        logger.error(f"Ошибка обработки вебхука: {e}")
        return {
            "status": "error",
            "message": str(e)
        }

class WebhookHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        """Обработка POST запросов от API Точки"""
        try:
            if self.path not in ['/webhook', '/webhook/']:
                self.send_response(404)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Not found"}).encode())
                return

            client_ip = self.headers.get('X-Real-IP') or self.headers.get('X-Forwarded-For') or self.client_address[0]
            logger.info(f"Webhook request from IP: {client_ip}")

            content_length = int(self.headers.get('Content-Length', 0))
            if content_length == 0:
                self.send_response(400)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Empty request body"}).encode())
                return

            # Читаем данные
            post_data = self.rfile.read(content_length)
            
            # Парсим JSON
            try:
                webhook_data = json.loads(post_data.decode('utf-8'))
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON in webhook: {e}")
                self.send_response(400)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Invalid JSON"}).encode())
                return

            logger.info(f"Получен вебхук: {webhook_data}")

            # Обрабатываем вебхук
            result = handle_webhook_data(webhook_data)
            logger.info(f"Результат обработки: {result}")
            
            # Отправляем успешный ответ
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())

        except Exception as e:
            logger.error(f"Ошибка при обработке вебхука: {e}", exc_info=True)
            self.send_response(500)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Internal server error"}).encode())

    def do_GET(self):
        """Обработка GET запросов для проверки работы сервера"""
        parsed_url = urlparse(self.path)
        
        if parsed_url.path in ['/health', '/webhook/health']:
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            response = {
                "status": "ok", 
                "message": "Webhook server is running",
                "version": "1.0.0"
            }
            self.wfile.write(json.dumps(response).encode())
        else:
            self.send_response(404)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Not found"}).encode())

    def log_message(self, format, *args):
        client_ip = self.headers.get('X-Real-IP') if hasattr(self, 'headers') else self.address_string()
        logger.info(f"{client_ip} - {format % args}")

class ThreadedHTTPServer(HTTPServer):
    """HTTP сервер с поддержкой многопоточности"""
    def __init__(self, server_address, RequestHandlerClass):
        super().__init__(server_address, RequestHandlerClass)
        self.daemon_threads = True

def start_webhook_server(host='0.0.0.0', port=8080):
    """Запуск вебхук сервера"""
    server_address = (host, port)
    httpd = ThreadedHTTPServer(server_address, WebhookHandler)
    
    logger.info(f"🚀 Production webhook server started on http://{host}:{port}")
    logger.info(f"📡 Webhook endpoint: /webhook")
    logger.info(f"🏥 Health check: /health")
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        logger.info("🛑 Server stopped")
        httpd.server_close()

if __name__ == "__main__":
    host = os.getenv('WEBHOOK_HOST', '0.0.0.0')
    port = int(os.getenv('WEBHOOK_PORT', '8080'))
    
    # Запуск сервера
    start_webhook_server(host, port)