
const API = 'http://localhost:8100/api';
const STORE_ID = 1;

const $ = (selector) => document.querySelector(selector);

let inventory = [];
let products = [];
let finance = null;
let store = null;
let game = null;
let events = [];
let operations = [];
let currentSection = 'shop';

const panel = document.createElement('section');
panel.id = 'api-game-panel';
panel.className = 'parchment-panel';
panel.style.cssText = `
    margin-top: 20px;
    padding: 22px;
    color: #33231d;
    background: #e8d8b7;
    border: 2px solid #987044;
    border-radius: 10px;
    min-height: 180px;
    box-shadow: 0 5px 18px #0005;
`;

const actionBar = $('.action-bar');
if (actionBar) {
    actionBar.insertAdjacentElement('afterend', panel);
}

const style = document.createElement('style');
style.textContent = `
#api-game-panel h2 { margin: 0 0 16px; color: #512b30; }
#api-game-panel h3 { color: #512b30; margin: 18px 0 10px; }
#api-game-panel .api-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit,minmax(145px,1fr));
    gap: 12px;
    margin: 14px 0;
}
#api-game-panel .api-card {
    background: #f4e8cf;
    border: 1px solid #b99a6c;
    border-radius: 7px;
    padding: 13px;
}
#api-game-panel .api-card strong {
    display: block;
    font-size: 20px;
    color: #28543f;
    margin-top: 6px;
}
#api-game-panel .api-form {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: end;
    margin: 12px 0;
}
#api-game-panel label {
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 13px;
}
#api-game-panel input, #api-game-panel select {
    padding: 10px;
    border: 1px solid #987044;
    border-radius: 5px;
    background: #fff9eb;
    color: #33231d;
    min-width: 130px;
}
#api-game-panel button {
    padding: 10px 15px;
    background: #542b35;
    color: #f5e5c5;
    border: 1px solid #9b7545;
    border-radius: 5px;
    cursor: pointer;
    font-weight: bold;
}
#api-game-panel button:hover { background: #70404a; }
#api-game-panel button:disabled { opacity: .5; cursor: wait; }
#api-game-panel .api-table-wrap { overflow-x: auto; }
#api-game-panel table { width: 100%; border-collapse: collapse; margin-top: 12px; }
#api-game-panel th, #api-game-panel td {
    text-align: left;
    padding: 9px;
    border-bottom: 1px solid #b99a6c;
}
#api-game-panel th { color: #512b30; }
#api-game-panel .api-muted { color: #75624b; }
#api-game-panel .api-event {
    padding: 10px;
    margin: 8px 0;
    background: #f4e8cf;
    border-left: 4px solid #987044;
    border-radius: 4px;
}
#api-game-panel .api-message {
    padding: 10px;
    margin: 10px 0;
    border-radius: 5px;
    background: #f4e8cf;
}
#api-game-panel .api-error { color: #9b2635; }
@media(max-width:600px) {
    #api-game-panel { padding: 13px; }
    #api-game-panel .api-form { align-items: stretch; flex-direction: column; }
}
`;
document.head.appendChild(style);

function escapeHTML(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    })[char]);
}

function money(value) {
    return Number(value || 0).toLocaleString('ru-RU', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    }) + ' ₽';
}

function showMessage(message, isError = false) {
    const old = $('#api-message');
    if (old) old.remove();

    const element = document.createElement('div');
    element.id = 'api-message';
    element.className = 'api-message' + (isError ? ' api-error' : '');
    element.textContent = message;

    panel.prepend(element);
}

async function request(path, options = {}) {
    const response = await fetch(API + path, {
        ...options,
        headers: {
            'Content-Type': 'application/json',
            ...(options.headers || {})
        }
    });

    const text = await response.text();
    let data = null;

    try {
        data = text ? JSON.parse(text) : null;
    } catch {
        data = text;
    }

    if (!response.ok) {
        const detail = data?.detail || data?.message || text;
        throw new Error(detail || `Ошибка сервера: ${response.status}`);
    }

    return data;
}

async function loadData() {
    const results = await Promise.allSettled([
        request('/stores'),
        request(`/stores/${STORE_ID}/inventory`),
        request('/products'),
        request(`/stores/${STORE_ID}/finance`),
        request(`/stores/${STORE_ID}/game`),
        request(`/stores/${STORE_ID}/game/events?limit=20`),
        request(`/stores/${STORE_ID}/operations?limit=50`)
    ]);

    const [stores, stock, catalog, finances, clock, customerEvents, history] = results;

    if (stores.status === 'fulfilled') store = stores.value.find(item => item.id === STORE_ID) || null;
    if (stock.status === 'fulfilled') inventory = stock.value;
    if (catalog.status === 'fulfilled') products = catalog.value;
    if (finances.status === 'fulfilled') finance = finances.value;
    if (clock.status === 'fulfilled') game = clock.value;
    if (customerEvents.status === 'fulfilled') events = customerEvents.value;
    if (history.status === 'fulfilled') operations = history.value;

    updateHeader();

    const errors = results
        .filter(item => item.status === 'rejected')
        .map(item => item.reason.message);

    if (errors.length) {
        showMessage('Не удалось загрузить часть данных: ' + errors.join('; '), true);
    }
}

function updateHeader() {
    if (finance && $('#gold-value')) {
        $('#gold-value').textContent = money(finance.cash_balance);
    }

    if (game) {
        if ($('#game-time')) {
            $('#game-time').textContent = game.current_time;
        }

        if ($('#day-label')) {
            $('#day-label').textContent = `День ${game.day_number}`;
        }
    }

    if ($('#reputation-value')) {
        $('#reputation-value').textContent = store ? String(store.reputation) + '/100' : '';
    }

    const status = $('#scene-status');
    if (status) status.textContent = 'Связь с игровым миром установлена';
}

function titleFor(section) {
    const titles = {
        shop: ['Старая лавка', 'Управляйте своим торговым владением.'],
        inventory: ['Склад и товары', 'Остатки, цены и ассортимент вашей лавки.'],
        suppliers: ['Закупки', 'Пополняйте запасы товаров.'],
        finance: ['Казна и финансы', 'Полная финансовая картина вашего дела.'],
        history: ['История операций', 'Журнал закупок, продаж и изъятий.'],
        automation: ['Автоматизация', 'Настройки автоматических заказов появятся на следующем этапе.'],
        development: ['Развитие владения', 'Путь от маленькой лавки до торговой сети.']
    };

    return titles[section] || titles.shop;
}

function render() {
    const [title, description] = titleFor(currentSection);

    if ($('#section-title')) $('#section-title').textContent = title;
    if ($('#section-description')) $('#section-description').textContent = description;

    document.querySelectorAll('.nav-button').forEach(button => {
        button.classList.toggle('active', button.dataset.section === currentSection);
    });

    if (currentSection === 'shop') renderShop();
    if (currentSection === 'inventory') renderInventory();
    if (currentSection === 'suppliers') renderSuppliers();
    if (currentSection === 'finance') renderFinance();
    if (currentSection === 'history') renderHistory();
    if (currentSection === 'automation') renderAutomation();
    if (currentSection === 'development') renderDevelopment();
}

function renderShop() {
    panel.innerHTML = `
        <h2>✧ Управление лавкой</h2>
        <div class="api-grid">
            <div class="api-card">Казна<strong>${money(finance?.cash_balance)}</strong></div>
            <div class="api-card">Выручка<strong>${money(finance?.revenue)}</strong></div>
            <div class="api-card">Чистая прибыль<strong>${money(finance?.net_profit)}</strong></div>
            <div class="api-card">Игровой день<strong>${game?.day_number ?? '—'}</strong></div>
        </div>
        <h3>Игровое время</h3>
        <p>Сейчас ${escapeHTML(game?.current_time || '—')}. День ${game?.day_number ?? '—'}.</p>
        <div class="api-form">
            <button data-action="advance" data-minutes="30">Пройти 30 минут</button>
            <button data-action="advance" data-minutes="60">Пройти 1 час</button>
            <button data-action="refresh">Обновить данные</button>
        </div>
        <h3>Последние события</h3>
        ${renderEventList(5)}
    `;
}

function renderInventory() {
    panel.innerHTML = `
        <h2>✧ Склад и товары</h2>
        <div class="api-table-wrap">
        <table>
            <thead><tr><th>Товар</th><th>Категория</th><th>Остаток</th><th>Себестоимость</th><th>Цена продажи</th></tr></thead>
            <tbody>
            ${inventory.map(item => `
                <tr>
                    <td>${escapeHTML(item.product_name)}</td>
                    <td>${escapeHTML(item.category)}</td>
                    <td>${item.quantity}</td>
                    <td>${money(item.average_cost)}</td>
                    <td>${money(item.selling_price)}</td>
                </tr>
            `).join('') || '<tr><td colspan="5">На складе пока нет товаров.</td></tr>'}
            </tbody>
        </table>
        </div>
        <p class="api-muted">Всего товарных позиций: ${inventory.length}</p>
        <div class="api-form">
            <button data-action="section" data-target="suppliers">Перейти к закупкам</button>
            <button data-action="refresh">Обновить склад</button>
        </div>
    `;
}

function productOptions(onlyStock = false) {
    const source = onlyStock
        ? inventory.filter(item => item.quantity > 0).map(item => ({
            id: item.product_id,
            name: item.product_name,
            quantity: item.quantity
        }))
        : products;

    return source.map(item => `
        <option value="${item.id}">
            ${escapeHTML(item.name)}${onlyStock ? ` (остаток: ${item.quantity})` : ''}
        </option>
    `).join('');
}

function renderSuppliers() {
    panel.innerHTML = `
        <h2>✧ Торговые операции</h2>
        <h3>Закупка товара</h3>
        <form class="api-form" data-form="purchase">
            <label>Товар<select name="product_id" required>${productOptions()}</select></label>
            <label>Количество<input name="quantity" type="number" min="1" value="5" required></label>
            <button type="submit">Заказать товар</button>
        </form>
        <p class="api-muted">Стоимость закупки списывается с кассы по закупочной цене товара.</p>
        <h3>Продажа товара</h3>
        <form class="api-form" data-form="sale">
            <label>Товар<select name="product_id" required>${productOptions(true)}</select></label>
            <label>Количество<input name="quantity" type="number" min="1" value="1" required></label>
            <button type="submit" ${inventory.every(item => item.quantity <= 0) ? 'disabled' : ''}>Продать товар</button>
        </form>
        <h3>Изъятие денег владельцем</h3>
        <form class="api-form" data-form="withdrawal">
            <label>Сумма ₽<input name="amount" type="number" min="0.01" step="0.01" required></label>
            <button type="submit">Забрать из кассы</button>
        </form>
    `;
}

function renderFinance() {
    panel.innerHTML = `
        <h2>✧ Финансовая сводка</h2>
        <div class="api-grid">
            ${financeCard('Стартовый капитал', finance?.initial_capital)}
            ${financeCard('Закупки', finance?.purchases_total)}
            ${financeCard('Выручка', finance?.revenue)}
            ${financeCard('Себестоимость продаж', finance?.cost_of_goods)}
            ${financeCard('Валовая прибыль', finance?.gross_profit)}
            ${financeCard('Расходы', finance?.expenses)}
            ${financeCard('Чистая прибыль', finance?.net_profit)}
            ${financeCard('Изъятия владельца', finance?.owner_withdrawals)}
            ${financeCard('Деньги в кассе', finance?.cash_balance)}
        </div>
        <p>Всего операций: <strong>${finance?.operations_count ?? 0}</strong></p>
        <button data-action="refresh">Обновить финансовую сводку</button>
    `;
}

function financeCard(label, value) {
    return `<div class="api-card">${label}<strong>${money(value)}</strong></div>`;
}

function renderHistory() {
    panel.innerHTML = `
        <h2>✧ Журнал операций</h2>
        <div class="api-table-wrap">
        <table>
            <thead><tr><th>№</th><th>Тип</th><th>Описание</th><th>Выручка</th><th>Прибыль</th></tr></thead>
            <tbody>
            ${operations.map(item => `
                <tr>
                    <td>${item.id}</td>
                    <td>${escapeHTML(operationName(item.operation_type))}</td>
                    <td>${escapeHTML(item.description || (item.items || []).map(x => `${x.product_name} × ${x.quantity}`).join(', '))}</td>
                    <td>${money(item.revenue)}</td>
                    <td>${money(item.profit)}</td>
                </tr>
            `).join('') || '<tr><td colspan="5">Операций пока нет.</td></tr>'}
            </tbody>
        </table>
        </div>
    `;
}

function operationName(type) {
    const names = {
        initial_capital: 'Стартовый капитал',
        purchase: 'Закупка',
        sale: 'Продажа',
        withdrawal: 'Изъятие',
        expense: 'Расход'
    };
    return names[type] || type;
}

function renderEventList(limit = 20) {
    if (!events.length) return '<p class="api-muted">Событий пока нет.</p>';

    return events.slice(0, limit).map(event => `
        <div class="api-event">
            <strong>День ${event.day_number}, ${formatMinutes(event.minute_of_day)}</strong>
            <div>${escapeHTML(event.message)}</div>
        </div>
    `).join('');
}

function formatMinutes(value) {
    const hours = Math.floor(value / 60);
    const minutes = value % 60;
    return String(hours).padStart(2, '0') + ':' + String(minutes).padStart(2, '0');
}

function renderAutomation() {
    panel.innerHTML = `
        <h2>✧ Автоматизация торговли</h2>
        <p>Этот раздел будет подключён следующим этапом.</p>
        <p>Планируемая функция: автоматический заказ товара, когда остаток опускается ниже установленного значения.</p>
        <p class="api-muted">Пока автоматические заказы не выполняются.</p>
    `;
}

function renderDevelopment() {
    panel.innerHTML = `
        <h2>✧ Развитие торгового владения</h2>
        <div class="api-card">
            <strong>Первый этап — Ларёк</strong>
            Небольшой ассортимент, ручные закупки и управление первой торговой точкой.
        </div>
        <p>Следующие этапы: полноценный магазин, затем торговая сеть.</p>
        <p class="api-muted">Условия перехода и улучшения будут реализованы отдельным этапом.</p>
    `;
}

async function advanceTime(minutes) {
    await request(`/stores/${STORE_ID}/game/advance`, {
        method: 'POST',
        body: JSON.stringify({ minutes })
    });

    await loadData();
    render();
    showMessage(`Игровое время продвинуто на ${minutes} минут. Покупатели обработаны.`);
}

async function submitTransaction(form) {
    const data = new FormData(form);
    const type = form.dataset.form;

    if (type === 'withdrawal') {
        await request(`/stores/${STORE_ID}/withdrawals`, {
            method: 'POST',
            body: JSON.stringify({ amount: Number(data.get('amount')) })
        });
    } else {
        const payload = {
            product_id: Number(data.get('product_id')),
            quantity: Number(data.get('quantity'))
        };

        const endpoint = type === 'purchase' ? 'purchases' : 'sales';

        await request(`/stores/${STORE_ID}/${endpoint}`, {
            method: 'POST',
            body: JSON.stringify(payload)
        });
    }

    await loadData();
    render();
    showMessage('Операция успешно выполнена. Данные магазина обновлены.');
}

document.addEventListener('click', async event => {
    const button = event.target.closest('[data-action], [data-section]');
    if (!button) return;

    if (button.dataset.section) {
        currentSection = button.dataset.section;
        render();
        return;
    }

    const action = button.dataset.action;

    try {
        if (action === 'section') {
            currentSection = button.dataset.target;
            render();
        }

        if (action === 'refresh') {
            await loadData();
            render();
            showMessage('Данные обновлены.');
        }

        if (action === 'advance') {
            const minutes = Number(button.dataset.minutes);
            if (confirm(`Продвинуть игровое время на ${minutes} минут? За это время могут произойти продажи.`)) {
                button.disabled = true;
                await advanceTime(minutes);
            }
        }
    } catch (error) {
        showMessage(error.message, true);
    } finally {
        if (button.isConnected) button.disabled = false;
    }
});

document.addEventListener('submit', async event => {
    const form = event.target.closest('[data-form]');
    if (!form) return;

    event.preventDefault();

    const submitButton = form.querySelector('button[type="submit"]');
    if (submitButton) submitButton.disabled = true;

    try {
        await submitTransaction(form);
    } catch (error) {
        showMessage(error.message, true);
    } finally {
        if (submitButton?.isConnected) submitButton.disabled = false;
    }
});

async function startGameInterface() {
    panel.innerHTML = '<h2>Пробуждение торгового королевства...</h2>';

    try {
        await loadData();
        render();
    } catch (error) {
        panel.innerHTML = '<h2>Не удалось подключиться к игровому миру</h2>';
        showMessage(error.message, true);
    }
}

startGameInterface();
