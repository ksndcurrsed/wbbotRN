// Telegram Web App JavaScript

// Инициализация Telegram Web App
let tg = null;

document.addEventListener('DOMContentLoaded', function() {
    // Проверяем, что мы в Telegram Web App
    if (window.Telegram && window.Telegram.WebApp) {
        tg = window.Telegram.WebApp;
        
        tg.ready();
        tg.expand();
        
        setTheme();
        
        setupEventListeners();
        
        console.log('Telegram Web App initialized');
    } else {
        console.log('Not running in Telegram Web App');
    }
});

// Установка темы
function setTheme() {
    if (tg && tg.colorScheme === 'dark') {
        document.body.classList.add('dark-theme');
    } else {
        document.body.classList.remove('dark-theme');
    }
}

// Настройка обработчиков событий
function setupEventListeners() {
    if (tg) {
        tg.onEvent('themeChanged', setTheme);
    }
    
    document.addEventListener('click', function(e) {
        if (e.target.classList.contains('btn')) {
            handleButtonClick(e.target);
        }
    });
}

// Обработка кликов по кнопкам
function handleButtonClick(button) {
    const action = button.dataset.action;
    
    if (action) {
        switch(action) {
            case 'back':
                if (tg) {
                    tg.close();
                }
                break;
            case 'main':
                window.location.href = '/webapp/';
                break;
            case 'requests':
                window.location.href = '/webapp/requests/';
                break;
            case 'statistics':
                window.location.href = '/webapp/statistics/';
                break;
            case 'analytics':
                window.location.href = '/webapp/analytics/';
                break;
            case 'quotas':
                window.location.href = '/webapp/quotas/';
                break;
            case 'redistribution':
                window.location.href = '/webapp/redistribution/';
                break;
        }
    }
}

// Функция для показа уведомлений
function showNotification(message, type = 'info') {
    if (tg && tg.showAlert) {
        tg.showAlert(message);
    } else {
        alert(message);
    }
}

// Функция для показа подтверждения
function showConfirm(message, callback) {
    if (tg && tg.showConfirm) {
        tg.showConfirm(message, callback);
    } else {
        if (confirm(message)) {
            callback(true);
        } else {
            callback(false);
        }
    }
}

// Функция для загрузки данных
function loadData(url, callback) {
    fetch(url)
        .then(response => {
            if (!response.ok) {
                throw new Error('Network response was not ok');
            }
            return response.json();
        })
        .then(data => {
            callback(null, data);
        })
        .catch(error => {
            console.error('Error loading data:', error);
            callback(error, null);
        });
}

// Функция для отправки данных
function sendData(url, data, callback) {
    fetch(url, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCSRFToken()
        },
        body: JSON.stringify(data)
    })
    .then(response => {
        if (!response.ok) {
            throw new Error('Network response was not ok');
        }
        return response.json();
    })
    .then(data => {
        callback(null, data);
    })
    .catch(error => {
        console.error('Error sending data:', error);
        callback(error, null);
    });
}

// Получение CSRF токена
function getCSRFToken() {
    const token = document.querySelector('meta[name="csrf-token"]');
    return token ? token.getAttribute('content') : '';
}

// Функция для форматирования даты
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleString('ru-RU', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit'
    });
}

// Функция для форматирования чисел
function formatNumber(number) {
    return new Intl.NumberFormat('ru-RU').format(number);
}

// Функция для создания элементов загрузки
function createLoadingElement() {
    const loading = document.createElement('div');
    loading.className = 'text-center';
    loading.innerHTML = `
        <div class="spinner-border" role="status">
            <span class="visually-hidden">Загрузка...</span>
        </div>
        <p class="mt-2">Загрузка данных...</p>
    `;
    return loading;
}

// Функция для создания элемента ошибки
function createErrorElement(message) {
    const error = document.createElement('div');
    error.className = 'alert alert-danger';
    error.textContent = message || 'Произошла ошибка при загрузке данных';
    return error;
}

// Система безопасного автообновления
class SafeAutoRefresh {
    constructor(options = {}) {
        this.enabled = options.enabled !== false;
        this.interval = options.interval || 5000; // 5 секунд по умолчанию
        this.maxRetries = options.maxRetries || 3;
        this.retryDelay = options.retryDelay || 1000;
        this.retryCount = 0;
        this.timer = null;
        this.isUpdating = false;
        this.lastUpdate = null;
        this.updateCallbacks = [];
        
        // Защита от перегрузки - минимальный интервал 3 секунды
        if (this.interval < 3000) {
            console.warn('SafeAutoRefresh: Интервал обновления слишком мал, установлен минимум 3 секунды');
            this.interval = 3000;
        }
        
        this.init();
    }
    
    init() {
        if (this.enabled) {
            this.start();
        }
        
        // Добавляем обработчик видимости страницы
        document.addEventListener('visibilitychange', () => {
            if (document.hidden) {
                this.pause();
            } else {
                this.resume();
            }
        });
    }
    
    start() {
        if (this.timer) return;
        
        console.log(`SafeAutoRefresh: Запуск автообновления каждые ${this.interval}мс`);
        this.timer = setInterval(() => {
            this.performUpdate();
        }, this.interval);
    }
    
    stop() {
        if (this.timer) {
            clearInterval(this.timer);
            this.timer = null;
            console.log('SafeAutoRefresh: Автообновление остановлено');
        }
    }
    
    pause() {
        if (this.timer) {
            clearInterval(this.timer);
            this.timer = null;
            console.log('SafeAutoRefresh: Автообновление приостановлено (страница неактивна)');
        }
    }
    
    resume() {
        if (this.enabled && !this.timer) {
            this.start();
        }
    }
    
    async performUpdate() {
        if (this.isUpdating) {
            console.log('SafeAutoRefresh: Обновление уже выполняется, пропускаем');
            return;
        }
        
        this.isUpdating = true;
        
        try {
            const user_id = this.getUserId();
            if (!user_id) {
                console.warn('SafeAutoRefresh: user_id не найден, пропускаем обновление');
                return;
            }
            
            const response = await fetch(`/webapp/api/check-updates/?user_id=${user_id}`, {
                method: 'GET',
                headers: {
                    'Cache-Control': 'no-cache',
                    'Pragma': 'no-cache'
                }
            });
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            
            const data = await response.json();
            
            if (data.error) {
                throw new Error(data.error);
            }
            
            // Проверяем, есть ли реальные изменения
            if (this.hasChanges(data)) {
                console.log('SafeAutoRefresh: Обнаружены изменения, обновляем данные');
                this.updateUI(data);
                this.lastUpdate = data;
            } else {
                console.log('SafeAutoRefresh: Изменений не обнаружено');
            }
            
            // Сбрасываем счетчик ошибок при успехе
            this.retryCount = 0;
            
        } catch (error) {
            console.error('SafeAutoRefresh: Ошибка обновления:', error);
            this.handleError(error);
        } finally {
            this.isUpdating = false;
        }
    }
    
    hasChanges(newData) {
        if (!this.lastUpdate) return true;
        
        return newData.balance !== this.lastUpdate.balance || 
               newData.subscription_status !== this.lastUpdate.subscription_status;
    }
    
    updateUI(data) {
        // Обновляем только критически важные элементы без перезагрузки страницы
        
        // Обновляем баланс
        const balanceElements = document.querySelectorAll('[data-balance]');
        balanceElements.forEach(el => {
            if (el.textContent !== data.balance.toString()) {
                el.textContent = data.balance;
                el.classList.add('updated');
                setTimeout(() => el.classList.remove('updated'), 2000);
            }
        });
        
        // Обновляем статус подписки
        const statusElements = document.querySelectorAll('[data-subscription-status]');
        statusElements.forEach(el => {
            if (el.textContent !== data.subscription_status) {
                el.textContent = data.subscription_status;
                el.classList.add('updated');
                setTimeout(() => el.classList.remove('updated'), 2000);
            }
        });
        
        // Вызываем пользовательские колбэки
        this.updateCallbacks.forEach(callback => {
            try {
                callback(data);
            } catch (error) {
                console.error('SafeAutoRefresh: Ошибка в пользовательском колбэке:', error);
            }
        });
    }
    
    handleError(error) {
        this.retryCount++;
        
        if (this.retryCount >= this.maxRetries) {
            console.error(`SafeAutoRefresh: Достигнут лимит попыток (${this.maxRetries}), останавливаем автообновление`);
            this.stop();
            
            // Показываем уведомление пользователю
            this.showErrorNotification('Автообновление остановлено из-за ошибок');
        } else {
            console.log(`SafeAutoRefresh: Повторная попытка ${this.retryCount}/${this.maxRetries} через ${this.retryDelay}мс`);
            setTimeout(() => {
                this.performUpdate();
            }, this.retryDelay);
        }
    }
    
    getUserId() {
        // Пытаемся получить user_id из разных источников
        const urlParams = new URLSearchParams(window.location.search);
        let user_id = urlParams.get('user_id');
        
        if (!user_id) {
            // Ищем в data-атрибутах
            const userElement = document.querySelector('[data-user-id]');
            if (userElement) {
                user_id = userElement.dataset.userId;
            }
        }
        
        return user_id;
    }
    
    showErrorNotification(message) {
        if (window.TelegramWebApp && window.TelegramWebApp.showNotification) {
            window.TelegramWebApp.showNotification(message, 'error');
        } else {
            console.error(message);
        }
    }
    
    // Публичные методы для управления
    enable() {
        this.enabled = true;
        this.start();
    }
    
    disable() {
        this.enabled = false;
        this.stop();
    }
    
    setInterval(interval) {
        if (interval < 3000) {
            console.warn('SafeAutoRefresh: Интервал слишком мал, установлен минимум 3 секунды');
            interval = 3000;
        }
        
        this.interval = interval;
        
        if (this.enabled) {
            this.stop();
            this.start();
        }
    }
    
    onUpdate(callback) {
        if (typeof callback === 'function') {
            this.updateCallbacks.push(callback);
        }
    }
    
    getStatus() {
        return {
            enabled: this.enabled,
            interval: this.interval,
            isUpdating: this.isUpdating,
            lastUpdate: this.lastUpdate,
            retryCount: this.retryCount
        };
    }
}

// Создаем глобальный экземпляр автообновления
window.autoRefresh = new SafeAutoRefresh({
    enabled: true,
    interval: 5000, // 5 секунд
    maxRetries: 3,
    retryDelay: 1000
});

// Добавляем в глобальный объект
window.TelegramWebApp.autoRefresh = window.autoRefresh;

// Экспорт функций для использования в других скриптах
window.TelegramWebApp = {
    showNotification,
    showConfirm,
    loadData,
    sendData,
    formatDate,
    formatNumber,
    createLoadingElement,
    createErrorElement
}; 