
const API = 'http://localhost:8100/api';

function currentStoreId() {
    return selectedStoreId;
}

const $ = (selector) => document.querySelector(selector);

let inventory = [];
let products = [];
let finance = null;
let store = null;
let game = null;
let events = [];
let operations = [];
let reconciliation = null;
let currentSection = 'shop';
let expandedOperationId = null;
let historyFilters = {
    q: '',
    operation_type: '',
    date_from: '',
    date_to: ''
};
let financeDates = {
    date_from: '',
    date_to: ''
};
let automationRules = [];
let automationEvents = [];
let editingRuleId = null;
let progression = null;
let networkFinance = null;
let demandState = null;
let ownerWallet = null;
let ownerTransfers = [];
let allStores = [];
let selectedStoreId = Number(localStorage.getItem('skazka-store-id') || 0);
let editingProductId = null;
let catalogFilters = {
    q: '',
    category: '',
    sort_by: 'name',
    sort_dir: 'asc'
};
let todayVisitorCount = null;
let failedLoads = [];
let gameError = null;
let walletError = null;
let sectionErrors = {};

class ApiError extends Error {
    constructor(message, status, path) {
        super(message);
        this.status = status;
        this.path = path;
    }
}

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
#api-game-panel .api-ok { color: #28543f; }
#api-game-panel .api-filters {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: end;
    margin: 12px 0;
}
#api-game-panel .api-subtable {
    width: 100%;
    margin: 8px 0 4px;
    background: #f8edd6;
}
#api-game-panel .api-op-main { cursor: pointer; }
#api-game-panel .api-op-main:hover { background: #f4e8cf; }
#api-game-panel .api-op-details td { background: #f8edd6; }
#api-game-panel .api-badge {
    display: inline-block;
    padding: 4px 10px;
    border-radius: 999px;
    font-weight: 700;
    font-size: 13px;
}
#api-game-panel .api-badge-ok { background: #d7ead4; color: #28543f; }
#api-game-panel .api-badge-bad { background: #f3d2d2; color: #9b2635; }
#api-game-panel .api-note {
    font-size: 13px;
    color: #75624b;
    margin: 8px 0 14px;
}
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
    const method = (options.method || 'GET').toUpperCase();
    const headers = { ...(options.headers || {}) };
    if (options.body && !headers['Content-Type']) {
        headers['Content-Type'] = 'application/json';
    }

    let response;
    try {
        response = await fetch(API + path, {
            ...options,
            method,
            headers
        });
    } catch (error) {
        throw new ApiError(
            `Нет связи с ${API}${path}: ${error.message}`,
            0,
            path
        );
    }

    const text = await response.text();
    let data = null;

    try {
        data = text ? JSON.parse(text) : null;
    } catch {
        data = text;
    }

    if (!response.ok) {
        throw new ApiError(
            formatApiError(data, text, response.status),
            response.status,
            path
        );
    }

    return data;
}

function formatApiError(data, text, status) {
    const detail = data && typeof data === 'object' ? data.detail : null;

    if (typeof detail === 'string' && detail.trim()) {
        if (detail === 'Not Found') {
            return 'Маршрут API не найден. Работающий backend не содержит этот раздел.';
        }
        return detail;
    }

    if (Array.isArray(detail)) {
        const parts = detail.map(item => {
            if (typeof item === 'string') return item;
            if (!item || typeof item !== 'object') return '';
            const location = Array.isArray(item.loc)
                ? item.loc.filter(part => part !== 'body' && part !== 'query').join('.')
                : '';
            const message = item.msg || item.message || '';
            if (location && message) return `${location}: ${message}`;
            return message;
        }).filter(Boolean);

        if (parts.length) return parts.join('; ');
    }

    if (detail && typeof detail === 'object') {
        const message = detail.msg || detail.message;
        if (message) return String(message);
    }

    if (typeof data?.message === 'string' && data.message.trim()) {
        return data.message;
    }

    if (typeof text === 'string' && text.trim() && !text.startsWith('{') && !text.startsWith('[')) {
        return text;
    }

    return `Ошибка сервера: ${status}`;
}

function queryString(params) {
    const search = new URLSearchParams();

    Object.entries(params).forEach(([key, value]) => {
        if (value === undefined || value === null || value === '') return;
        search.set(key, String(value));
    });

    const encoded = search.toString();
    return encoded ? `?${encoded}` : '';
}

async function loadData() {
    allStores = await request('/stores');
    if (!allStores.some(item => item.id === selectedStoreId)) {
        selectedStoreId = allStores[0]?.id || 0;
    }
    if (selectedStoreId) {
        localStorage.setItem('skazka-store-id', String(selectedStoreId));
    }
    store = allStores.find(item => item.id === selectedStoreId) || null;

    if (!selectedStoreId) {
        inventory = [];
        products = [];
        finance = null;
        game = null;
        events = [];
        operations = [];
        reconciliation = null;
        automationRules = [];
        automationEvents = [];
        progression = null;
        networkFinance = null;
        demandState = null;
        ownerWallet = null;
        ownerTransfers = [];
        todayVisitorCount = null;
        failedLoads = [];
        gameError = null;
        walletError = null;
        sectionErrors = {};
        updateHeader();
        return;
    }

    inventory = [];
    products = [];
    finance = null;
    game = null;
    events = [];
    operations = [];
    reconciliation = null;
    automationRules = [];
    automationEvents = [];
    progression = null;
    networkFinance = null;
    demandState = null;
    ownerWallet = null;
    ownerTransfers = [];

    const id = selectedStoreId;
    const results = await Promise.allSettled([
        request(`/stores/${id}/inventory${queryString({
            sort_by: ['name', 'quantity', 'selling_price', 'average_cost'].includes(catalogFilters.sort_by)
                ? catalogFilters.sort_by
                : 'name',
            sort_dir: catalogFilters.sort_dir
        })}`),
        request(`/products${queryString({
            store_id: id,
            q: catalogFilters.q,
            category: catalogFilters.category,
            sort_by: catalogFilters.sort_by,
            sort_dir: catalogFilters.sort_dir
        })}`),
        request(`/stores/${id}/finance${queryString(financeDates)}`),
        request(`/stores/${id}/game`),
        request(`/stores/${id}/game/events?limit=30`),
        request(`/stores/${id}/operations${queryString({
            limit: 100,
            q: historyFilters.q,
            operation_type: historyFilters.operation_type,
            date_from: historyFilters.date_from,
            date_to: historyFilters.date_to
        })}`),
        request(`/stores/${id}/cash-reconciliation`),
        request(`/stores/${id}/automation/rules`),
        request(`/stores/${id}/automation/events?limit=50`),
        request(`/stores/${id}/progression`),
        request(`/stores/${id}/demand`),
        request('/owner/wallet'),
        request('/owner/wallet/transfers?limit=50')
    ]);

    const [
        stock,
        catalog,
        finances,
        clock,
        customerEvents,
        history,
        cashCheck,
        rules,
        autoEvents,
        progress,
        demand,
        wallet,
        transfers
    ] = results;
    if (stock.status === 'fulfilled') inventory = stock.value;
    if (catalog.status === 'fulfilled') products = catalog.value;
    if (finances.status === 'fulfilled') finance = finances.value;
    gameError = clock.status === 'rejected' ? clock.reason : null;
    if (clock.status === 'fulfilled') game = clock.value;
    if (customerEvents.status === 'fulfilled') events = customerEvents.value;
    if (history.status === 'fulfilled') operations = history.value;
    if (cashCheck.status === 'fulfilled') reconciliation = cashCheck.value;
    if (rules.status === 'fulfilled') automationRules = rules.value;
    if (autoEvents.status === 'fulfilled') automationEvents = autoEvents.value;
    if (progress.status === 'fulfilled') progression = progress.value;
    if (demand.status === 'fulfilled') demandState = demand.value;
    walletError = wallet.status === 'rejected' ? wallet.reason : null;
    if (wallet.status === 'fulfilled') ownerWallet = wallet.value;
    if (transfers.status === 'fulfilled') ownerTransfers = transfers.value;

    failedLoads = [];
    const loadNames = [
        'inventory', 'products', 'finance', 'game', 'events', 'operations',
        'reconciliation', 'automation', 'automationEvents', 'progression',
        'demand', 'wallet', 'transfers'
    ];
    sectionErrors = {};
    results.forEach((item, index) => {
        if (item.status === 'rejected') {
            failedLoads.push(loadNames[index]);
            sectionErrors[loadNames[index]] = item.reason;
        }
    });

    todayVisitorCount = null;
    if (game?.day_number) {
        try {
            const todayEvents = await request(
                `/stores/${id}/game/events?day_number=${game.day_number}&limit=500`
            );
            todayVisitorCount = Array.isArray(todayEvents) ? todayEvents.length : null;
        } catch {
            todayVisitorCount = null;
        }
    }

    if (progression?.stage === 'chain' || (store && store.parent_store_id)) {
        try {
            networkFinance = await request(`/stores/${currentStoreId()}/network/finance`);
        } catch {
            networkFinance = null;
        }
    } else {
        networkFinance = null;
    }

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

    if ($('#owner-wallet-value')) {
        const node = $('#owner-wallet-value');
        if (ownerWallet && ownerWallet.cash_balance != null) {
            node.textContent = money(ownerWallet.cash_balance);
            node.removeAttribute('title');
        } else if (walletError) {
            node.textContent = walletError.status === 404
                ? 'Нет API'
                : 'Ошибка';
            node.title = walletError.message || 'Кошелёк не загружен';
        } else {
            node.textContent = 'Нет данных';
            node.removeAttribute('title');
        }
    }

    if ($('#game-time')) {
        $('#game-time').textContent = clockCaption(true);
        if (gameError && gameError.status !== 404) {
            $('#game-time').title = gameError.message;
        } else {
            $('#game-time').removeAttribute('title');
        }
    }

    if ($('#day-label')) {
        $('#day-label').textContent = game
            ? `День ${game.day_number}`
            : (gameError?.status === 404 ? 'Часы не созданы' : 'Игровой день');
    }

    if ($('#reputation-value')) {
        $('#reputation-value').textContent = store ? String(store.reputation) + '/100' : '';
    }

    const nameNode = document.querySelector('.store-name');
    if (nameNode && store) {
        nameNode.textContent = store.name;
    }

    const stageNode = document.querySelector('.store-stage');
    if (stageNode && progression) {
        stageNode.textContent = progression.stage_label;
    }

    const card = document.querySelector('.store-card');
    if (card && allStores.length) {
        const labels = {
            kiosk: 'Ларёк',
            store: 'Магазин',
            chain: 'Сеть'
        };
        card.innerHTML = `
            <div class="store-icon">🏚</div>
            <div class="store-card-body">
                <label class="store-name">Текущий магазин
                    <select class="store-switch" data-store-switch>
                        ${allStores.map(item => `
                            <option value="${item.id}" ${item.id === selectedStoreId ? 'selected' : ''}>
                                ${escapeHTML(item.name)} — ${labels[item.stage] || item.stage} — ${money(item.cash_balance)}
                            </option>
                        `).join('')}
                    </select>
                </label>
                <div class="store-stage">${escapeHTML(progression?.stage_label || '')}</div>
                <div class="store-stage">Товаров: ${inventory.length} · ${escapeHTML(clockCaption())}</div>
            </div>
        `;
    }

    const status = $('#scene-status');
    if (status) {
        status.textContent = failedLoads.length
            ? 'Часть данных не загрузилась'
            : 'Связь с игровым миром установлена';
    }

    const rank = $('#profile-rank');
    if (rank) {
        rank.textContent = progression?.stage_label || store?.name || 'Торговец';
    }

    const caption = $('#world-day-caption');
    if (caption) {
        caption.textContent = game
            ? `${game.current_time} · выбран ${store?.name || 'магазин'}`
            : 'Игровые часы не загружены';
    }

    renderRightColumn();
}

function clockCaption(compact = false) {
    if (game) {
        return compact
            ? `${game.current_time} · день ${game.day_number}`
            : `День ${game.day_number}, ${game.current_time}`;
    }
    if (gameError?.status === 404) return 'Часы не созданы';
    if (gameError) return compact ? 'Ошибка часов' : gameError.message;
    return 'Нет данных о времени';
}

function shopIsOpen() {
    if (!game) return null;
    const minute = Number(game.minute_of_day);
    return minute >= 480 && minute < 1200;
}

function renderRightColumn() {
    const stage = $('#status-stage');
    const openNode = $('#status-open');
    const cashNode = $('#status-cash');
    const skuNode = $('#status-sku');
    const visitorsNode = $('#status-visitors');
    const assortment = $('#status-assortment');
    const eventsNode = $('#status-events');
    const objectiveTitle = $('#objective-title');
    const objectiveText = $('#objective-text');
    const progressFill = $('#objective-progress');
    const progressCaption = $('#objective-caption');

    if (stage) {
        stage.textContent = progression?.stage_label || '—';
    }

    if (openNode) {
        const opened = shopIsOpen();
        if (opened === null) {
            openNode.textContent = failedLoads.includes('game') ? 'Нет данных' : '—';
            openNode.className = failedLoads.includes('game') ? 'status-error' : '';
        } else if (opened) {
            openNode.textContent = 'Открыто';
            openNode.className = 'status-ready';
        } else {
            openNode.textContent = 'Закрыто';
            openNode.className = 'status-closed';
        }
    }

    if (cashNode) {
        cashNode.textContent = finance ? money(finance.cash_balance) : '—';
    }

    if (skuNode) {
        skuNode.textContent = failedLoads.includes('inventory')
            ? 'Нет данных'
            : String(inventory.length);
    }

    if (visitorsNode) {
        if (todayVisitorCount === null) {
            visitorsNode.textContent = game ? 'Нет данных' : '—';
        } else {
            visitorsNode.textContent = String(todayVisitorCount);
        }
    }

    if (assortment) {
        if (failedLoads.includes('inventory')) {
            assortment.innerHTML = '<p class="right-error">Не удалось загрузить ассортимент выбранного магазина.</p>';
        } else if (!inventory.length) {
            assortment.innerHTML = '<p class="right-empty">В этом магазине пока нет товаров. Добавьте позиции на складе — здесь появятся остатки и цены.</p>';
        } else {
            const rows = inventory.slice(0, 8).map(item => `
                <tr>
                    <td>${escapeHTML(item.product_name || item.name || 'Товар')}</td>
                    <td>${item.quantity}</td>
                    <td>${money(item.purchase_price)}</td>
                    <td>${money(item.selling_price)}</td>
                </tr>
            `).join('');
            const extra = inventory.length > 8
                ? `<p class="right-empty">Ещё ${inventory.length - 8} позиций на складе.</p>`
                : '';
            assortment.innerHTML = `
                <table class="assortment-table">
                    <thead>
                        <tr>
                            <th>Товар</th>
                            <th>Ост.</th>
                            <th>Закупка</th>
                            <th>Продажа</th>
                        </tr>
                    </thead>
                    <tbody>${rows}</tbody>
                </table>
                ${extra}
            `;
        }
    }

    if (eventsNode) {
        if (failedLoads.includes('events')) {
            eventsNode.innerHTML = '<p class="right-error">Не удалось загрузить события.</p>';
        } else if (!events.length) {
            eventsNode.innerHTML = `
                <div class="event-placeholder">
                    <div class="event-rune">✦</div>
                    <strong>Пока тихо...</strong>
                    <p>Когда покупатели начнут заходить в лавку, здесь появятся новости о продажах и событиях.</p>
                </div>
            `;
        } else {
            eventsNode.innerHTML = events.slice(0, 5).map(event => `
                <div class="right-event">
                    <strong>День ${event.day_number}, ${formatMinutes(event.minute_of_day)} · ${escapeHTML(eventTypeLabel(event.event_type))}</strong>
                    ${escapeHTML(event.message)}
                </div>
            `).join('');
        }
    }

    if (objectiveTitle) {
        objectiveTitle.textContent = progression
            ? progression.stage_label
            : 'От ларька до торговой сети';
    }

    if (objectiveText) {
        if (!progression) {
            objectiveText.textContent = failedLoads.includes('progression')
                ? 'Не удалось загрузить развитие выбранного магазина.'
                : 'Развивайте своё дело, расширяйте ассортимент и открывайте новые магазины.';
        } else if (progression.next_stage_label) {
            const blockers = (progression.blockers || []).slice(0, 2).join(' ');
            objectiveText.textContent = blockers
                ? `Следующий этап: ${progression.next_stage_label}. ${blockers}`
                : `Можно готовить переход к этапу «${progression.next_stage_label}».`;
        } else {
            objectiveText.textContent = 'Сеть построена. Управляйте филиалами и кассой каждой точки отдельно.';
        }
    }

    const requirements = progression?.requirements || [];
    const met = requirements.filter(item => item.met).length;
    const percent = requirements.length
        ? Math.round((met / requirements.length) * 100)
        : (progression && !progression.next_stage ? 100 : 0);

    if (progressFill) {
        progressFill.style.width = `${percent}%`;
    }

    if (progressCaption) {
        if (!progression) {
            progressCaption.textContent = 'Ожидание данных о развитии';
        } else if (requirements.length) {
            progressCaption.textContent = `Условия этапа: ${met} из ${requirements.length}`;
        } else {
            progressCaption.textContent = progression.stage_label;
        }
    }
}

function titleFor(section) {
    const titles = {
        shop: ['Старая лавка', 'Управляйте своим торговым владением.'],
        inventory: ['Склад и товары', 'Остатки, цены и ассортимент вашей лавки.'],
        suppliers: ['Закупки', 'Пополняйте запасы товаров.'],
        finance: ['Казна и финансы', 'Полная финансовая картина вашего дела.'],
        history: ['История операций', 'Журнал закупок, продаж и изъятий.'],
        automation: ['Автоматизация', 'Правила автозакупки при низком остатке.'],
        development: ['Развитие владения', 'Переход от ларька к магазину и торговой сети.'],
        demand: ['Адаптация спроса', 'Коэффициенты влияют только на будущих покупателей.']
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
    if (currentSection === 'demand') renderDemand();
}

function renderShop() {
    const clockBlock = game
        ? `<p>Сейчас ${escapeHTML(game.current_time)}. День ${game.day_number}.</p>`
        : gameError?.status === 404
            ? `<p class="api-muted">Игровые часы не созданы. Создайте их, чтобы запускать ход времени.</p>
               <div class="api-form"><button data-action="create-clock">Создать игровые часы</button></div>`
            : `<p class="api-error">${escapeHTML(gameError?.message || 'Игровое время не загружено.')}</p>
               <div class="api-form"><button data-action="refresh">Повторить загрузку</button></div>`;

    panel.innerHTML = `
        <h2>✧ Управление лавкой</h2>
        ${sectionErrors.finance ? `<p class="api-error">Финансы: ${escapeHTML(sectionErrors.finance.message)}</p>` : ''}
        <div class="api-grid">
            <div class="api-card">Казна<strong>${finance ? money(finance.cash_balance) : 'Нет данных'}</strong></div>
            <div class="api-card">Выручка<strong>${finance ? money(finance.revenue) : 'Нет данных'}</strong></div>
            <div class="api-card">Чистая прибыль<strong>${finance ? money(finance.net_profit) : 'Нет данных'}</strong></div>
            <div class="api-card">Игровой день<strong>${game ? game.day_number : (gameError?.status === 404 ? 'не создан' : 'нет данных')}</strong></div>
        </div>
        <h3>Игровое время</h3>
        ${clockBlock}
        <div class="api-form">
            <button data-action="advance" data-minutes="30" ${game ? '' : 'disabled'}>Пройти 30 минут</button>
            <button data-action="advance" data-minutes="60" ${game ? '' : 'disabled'}>Пройти 1 час</button>
            <button data-action="advance" data-minutes="720" ${game ? '' : 'disabled'}>Пройти 12 часов</button>
            <button data-action="advance" data-minutes="1440" ${game ? '' : 'disabled'}>Пройти сутки</button>
            <button data-action="refresh">Обновить данные</button>
        </div>
        <h3>Последние события</h3>
        ${sectionErrors.events
            ? `<p class="api-error">${escapeHTML(sectionErrors.events.message)}</p>`
            : renderEventList(8)}
    `;
}

function renderInventory() {
    const editing = products.find(item => item.id === editingProductId);
    const categories = [...new Set(products.map(item => item.category).filter(Boolean))];
    const stockTotal = inventory.reduce(
        (sum, item) => sum + Number(item.stock_value || 0),
        0
    );

    panel.innerHTML = `
        <h2>✧ Склад и товары</h2>
        <p class="api-note">Закупочная и продажная цена задаются для текущего магазина. Другие филиалы не меняются. Старые операции и себестоимость не переписываются.</p>
        <form class="api-filters" data-form="catalog-filters">
            <label>Поиск<input name="q" value="${escapeHTML(catalogFilters.q)}" placeholder="Название"></label>
            <label>Категория
                <select name="category">
                    <option value="">Все</option>
                    ${categories.map(item => `
                        <option value="${escapeHTML(item)}" ${catalogFilters.category === item ? 'selected' : ''}>${escapeHTML(item)}</option>
                    `).join('')}
                </select>
            </label>
            <label>Сортировка
                <select name="sort_by">
                    <option value="name" ${catalogFilters.sort_by === 'name' ? 'selected' : ''}>Название</option>
                    <option value="selling_price" ${catalogFilters.sort_by === 'selling_price' ? 'selected' : ''}>Цена продажи</option>
                    <option value="purchase_price" ${catalogFilters.sort_by === 'purchase_price' ? 'selected' : ''}>Закупочная цена</option>
                    <option value="quantity" ${catalogFilters.sort_by === 'quantity' ? 'selected' : ''}>Остаток</option>
                </select>
            </label>
            <label>Порядок
                <select name="sort_dir">
                    <option value="asc" ${catalogFilters.sort_dir === 'asc' ? 'selected' : ''}>По возрастанию</option>
                    <option value="desc" ${catalogFilters.sort_dir === 'desc' ? 'selected' : ''}>По убыванию</option>
                </select>
            </label>
            <button type="submit">Применить</button>
            <button type="button" data-action="reset-catalog-filters">Сбросить</button>
        </form>
        <h3>${editing ? 'Изменить товар' : 'Новый товар'}</h3>
        <form class="api-form" data-form="${editing ? 'product-edit' : 'product-create'}">
            ${editing ? `<input type="hidden" name="product_id" value="${editing.id}">` : ''}
            <label>Название<input name="name" required maxlength="150" value="${escapeHTML(editing?.name || '')}"></label>
            <label>Категория<input name="category" required maxlength="100" value="${escapeHTML(editing?.category || 'Продукты')}"></label>
            <label>Описание<input name="description" maxlength="2000" value="${escapeHTML(editing?.description || '')}" placeholder="Необязательно"></label>
            <label>Закупка в этом магазине<input name="purchase_price" type="number" min="0.01" step="0.01" required value="${editing?.purchase_price || '10.00'}"></label>
            <label>Продажа в этом магазине<input name="selling_price" type="number" min="0.01" step="0.01" required value="${editing?.selling_price || '15.00'}"></label>
            <button type="submit">${editing ? 'Сохранить товар' : 'Создать товар'}</button>
            ${editing ? '<button type="button" data-action="cancel-product-edit">Отмена</button>' : ''}
        </form>
        <h3>Каталог</h3>
        <div class="api-table-wrap">
        <table>
            <thead><tr><th>Товар</th><th>Категория</th><th>Закупка</th><th>Продажа</th><th>Остаток здесь</th><th></th></tr></thead>
            <tbody>
            ${products.map(item => `
                <tr>
                    <td>${escapeHTML(item.name)}</td>
                    <td>${escapeHTML(item.category)}</td>
                    <td>${money(item.purchase_price)}</td>
                    <td>${money(item.selling_price)}</td>
                    <td>${item.quantity ?? '—'}</td>
                    <td>
                        <button type="button" data-action="edit-product" data-product-id="${item.id}">Изменить</button>
                    </td>
                </tr>
            `).join('') || '<tr><td colspan="6">Товаров нет.</td></tr>'}
            </tbody>
        </table>
        </div>
        <h3>Остатки текущего магазина</h3>
        <div class="api-table-wrap">
        <table>
            <thead><tr><th>Товар</th><th>Категория</th><th>Остаток</th><th>Закупка</th><th>Средняя себестоимость</th><th>Продажа</th><th>Стоимость запасов</th></tr></thead>
            <tbody>
            ${inventory.map(item => `
                <tr>
                    <td>${escapeHTML(item.product_name)}</td>
                    <td>${escapeHTML(item.category)}</td>
                    <td>${item.quantity}</td>
                    <td>${money(item.purchase_price)}</td>
                    <td>${money(item.average_cost)}</td>
                    <td>${money(item.selling_price)}</td>
                    <td>${money(item.stock_value)}</td>
                </tr>
            `).join('') || '<tr><td colspan="7">На складе пока нет товаров.</td></tr>'}
            </tbody>
        </table>
        </div>
        <p class="api-muted">Позиций на складе: ${inventory.length}. Суммарная стоимость запасов: ${money(stockTotal)}.</p>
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
        <h3>Кошелёк владельца</h3>
        <p class="api-muted">Личные деньги: <strong>${money(ownerWallet?.cash_balance)}</strong>. Это не касса магазина.</p>
        <form class="api-form" data-form="withdrawal">
            <label>Сумма ₽<input name="amount" type="number" min="0.01" step="0.01" required></label>
            <button type="submit">Снять в кошелёк</button>
        </form>
        <form class="api-form" data-form="deposit">
            <label>Сумма ₽<input name="amount" type="number" min="0.01" step="0.01" required></label>
            <button type="submit">Пополнить кассу</button>
        </form>
    `;
}

function renderFinance() {
    const balanced = reconciliation?.is_balanced;
    const badgeClass = balanced ? 'api-badge-ok' : 'api-badge-bad';

    panel.innerHTML = `
        <h2>✧ Финансовая сводка</h2>
        <p class="api-note">${escapeHTML(finance?.period_label || 'Период сводки не загружен.')}</p>
        <form class="api-filters" data-form="finance-period">
            <label>С даты (календарь UTC)<input name="date_from" type="date" value="${escapeHTML(financeDates.date_from)}"></label>
            <label>По дату (календарь UTC)<input name="date_to" type="date" value="${escapeHTML(financeDates.date_to)}"></label>
            <button type="submit">Показать период</button>
            <button type="button" data-action="reset-finance-period">Вся история</button>
        </form>
        <div class="api-grid">
            ${financeCard('Выручка', finance?.revenue)}
            ${financeCard('Себестоимость проданных товаров', finance?.cost_of_goods)}
            ${financeCard('Валовая прибыль', finance?.gross_profit)}
            ${financeCard('Расходы магазина', finance?.expenses)}
            ${financeCard('Чистая прибыль', finance?.net_profit)}
            ${financeCard('Закупки', finance?.purchases_total)}
            ${financeCard('Изъятия в кошелёк', finance?.owner_withdrawals)}
            ${financeCard('Пополнения из кошелька', finance?.owner_deposits)}
            ${financeCard('Касса магазина', finance?.cash_balance)}
            ${financeCard('Кошелёк владельца', ownerWallet?.cash_balance)}
        </div>
        <p class="api-note">Переводы между кассой и кошельком не входят в выручку, расходы и прибыль. Кошелёк общий для всей сети, касса — только у выбранного магазина.</p>
        <p class="api-note">Постоянные расходы списываются при закрытии лавки в 20:00: аренда, зарплата и коммунальные услуги. Если в кассе не хватает суммы на статью, она не проводится в долг. Тарифы заданы в игровой модели и не настраиваются.</p>
        <h3>Переводы касса ↔ кошелёк</h3>
        <form class="api-form" data-form="withdrawal">
            <label>Снять в кошелёк<input name="amount" type="number" min="0.01" step="0.01" required></label>
            <button type="submit">Снять в кошелёк</button>
        </form>
        <form class="api-form" data-form="deposit">
            <label>Пополнить кассу<input name="amount" type="number" min="0.01" step="0.01" required></label>
            <button type="submit">Пополнить кассу</button>
        </form>
        <div class="api-table-wrap">
        <table>
            <thead><tr><th>Время</th><th>Магазин</th><th>Тип</th><th>Касса</th><th>Кошелёк</th><th>Описание</th></tr></thead>
            <tbody>
            ${(ownerTransfers || []).map(item => `
                <tr>
                    <td>${formatOperationTime(item.created_at)}</td>
                    <td>${escapeHTML(item.store_name)}</td>
                    <td>${operationName(item.operation_type)}</td>
                    <td>${money(item.cash_delta)}</td>
                    <td>${money(item.owner_cash_delta)}</td>
                    <td>${escapeHTML(item.description)}</td>
                </tr>
            `).join('') || '<tr><td colspan="6">Переводов пока нет.</td></tr>'}
            </tbody>
        </table>
        </div>
        <p>Операций в выбранном периоде: <strong>${finance?.operations_count ?? 0}</strong></p>
        <h3>Сверка кассы</h3>
        <p class="api-note">${escapeHTML(reconciliation?.formula || 'Сверка строится по всей истории операций магазина, без учёта фильтров журнала.')}</p>
        <div class="api-grid">
            ${financeCard('Текущая касса', reconciliation?.current_cash)}
            ${financeCard('Начальный капитал', reconciliation?.initial_capital)}
            ${financeCard('SUM(cash_delta) без капитала', reconciliation?.operations_cash_delta)}
            ${financeCard('Расчётная касса', reconciliation?.calculated_cash)}
            ${financeCard('Разница', reconciliation?.difference)}
        </div>
        <p>
            Результат проверки:
            <span class="api-badge ${badgeClass}">${escapeHTML(reconciliation?.status_label || 'Нет данных')}</span>
        </p>
        <button data-action="refresh">Обновить финансовую сводку</button>
    `;
}

function financeCard(label, value) {
    return `<div class="api-card">${label}<strong>${money(value)}</strong></div>`;
}

function formatOperationTime(value) {
    if (!value) return '—';

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return escapeHTML(String(value));

    const formatted = date.toLocaleString('ru-RU', {
        timeZone: 'Europe/Moscow',
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
    });

    return `${formatted} (МСК)`;
}

function historyEmptyMessage() {
    const hasFilters = Boolean(
        historyFilters.q
        || historyFilters.operation_type
        || historyFilters.date_from
        || historyFilters.date_to
    );

    if (hasFilters) return 'По заданным условиям операции не найдены.';
    return 'Операций пока нет.';
}

function renderHistory() {
    const type = historyFilters.operation_type;

    panel.innerHTML = `
        <h2>✧ Журнал операций</h2>
        <p class="api-note">Поиск и фильтры выполняются на сервере. Даты — календарный UTC. Время в таблице показано по Москве, сохранённое значение не изменяется. Сверка кассы всегда считается по всей истории магазина.</p>
        <form class="api-filters" data-form="history-filters">
            <label>Поиск<input name="q" value="${escapeHTML(historyFilters.q)}" placeholder="Описание или товар"></label>
            <label>Тип
                <select name="operation_type">
                    <option value="" ${type === '' ? 'selected' : ''}>Все типы</option>
                    <option value="initial_capital" ${type === 'initial_capital' ? 'selected' : ''}>Стартовый капитал</option>
                    <option value="purchase" ${type === 'purchase' ? 'selected' : ''}>Закупка</option>
                    <option value="sale" ${type === 'sale' ? 'selected' : ''}>Продажа</option>
                    <option value="withdrawal" ${type === 'withdrawal' ? 'selected' : ''}>В кошелёк</option>
                    <option value="owner_deposit" ${type === 'owner_deposit' ? 'selected' : ''}>Из кошелька</option>
                    <option value="expense" ${type === 'expense' ? 'selected' : ''}>Расход</option>
                </select>
            </label>
            <label>С даты (UTC)<input name="date_from" type="date" value="${escapeHTML(historyFilters.date_from)}"></label>
            <label>По дату (UTC)<input name="date_to" type="date" value="${escapeHTML(historyFilters.date_to)}"></label>
            <button type="submit">Найти</button>
            <button type="button" data-action="reset-history-filters">Сбросить фильтры</button>
        </form>
        <div class="api-table-wrap">
        <table>
            <thead>
                <tr>
                    <th>Дата и время</th>
                    <th>Тип</th>
                    <th>Описание / товар</th>
                    <th>Кол-во</th>
                    <th>Цена</th>
                    <th>Сумма позиции</th>
                    <th>Выручка</th>
                    <th>Себестоимость</th>
                    <th>Расходы</th>
                    <th>Прибыль</th>
                    <th>Δ кассы</th>
                    <th>Δ владельца</th>
                </tr>
            </thead>
            <tbody>
            ${renderOperationRows()}
            </tbody>
        </table>
        </div>
        <p class="api-muted">Показано операций: ${operations.length} (не более 100). Нажмите на строку, чтобы раскрыть подробности.</p>
    `;
}

function renderOperationRows() {
    if (!operations.length) {
        return `<tr><td colspan="12">${escapeHTML(historyEmptyMessage())}</td></tr>`;
    }

    return operations.map(item => {
        const open = expandedOperationId === item.id;
        const itemRows = (item.items || []).map(line => `
            <tr>
                <td></td>
                <td></td>
                <td>${escapeHTML(line.product_name)}</td>
                <td>${line.quantity}</td>
                <td>${money(line.unit_price)}</td>
                <td>${money(line.line_total)}</td>
                <td></td><td></td><td></td><td></td><td></td><td></td>
            </tr>
        `).join('');

        const noItemsNote = (item.items || []).length
            ? ''
            : `<p class="api-muted">${escapeHTML(item.description || 'Операция без товарных позиций.')} Сумма по кассе: ${money(item.cash_delta)}.</p>`;

        return `
            <tr class="api-op-main" data-action="toggle-operation" data-operation-id="${item.id}">
                <td>${escapeHTML(formatOperationTime(item.created_at))}</td>
                <td>${escapeHTML(operationName(item.operation_type))}</td>
                <td>${escapeHTML(item.description || '—')}</td>
                <td></td>
                <td></td>
                <td></td>
                <td>${money(item.revenue)}</td>
                <td>${money(item.cost_of_goods)}</td>
                <td>${money(item.expense)}</td>
                <td>${money(item.profit)}</td>
                <td>${money(item.cash_delta)}</td>
                <td>${money(item.owner_cash_delta)}</td>
            </tr>
            ${itemRows}
            ${open ? `
                <tr class="api-op-details">
                    <td colspan="12">
                        <strong>Подробности операции №${item.id}</strong>
                        ${renderItemDetails(item)}
                        ${noItemsNote}
                    </td>
                </tr>
            ` : ''}
        `;
    }).join('');
}

function renderItemDetails(item) {
    if (!item.items || !item.items.length) return '';

    return `
        <table class="api-subtable">
            <thead>
                <tr>
                    <th>Товар</th>
                    <th>Количество</th>
                    <th>Цена за единицу</th>
                    <th>Себестоимость единицы</th>
                    <th>Сумма позиции</th>
                    <th>Изменение остатка</th>
                </tr>
            </thead>
            <tbody>
                ${item.items.map(line => `
                    <tr>
                        <td>${escapeHTML(line.product_name)}</td>
                        <td>${line.quantity}</td>
                        <td>${money(line.unit_price)}</td>
                        <td>${money(line.unit_cost)}</td>
                        <td>${money(line.line_total)}</td>
                        <td>${line.stock_delta}</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

function operationName(type) {
    const names = {
        initial_capital: 'Стартовый капитал',
        purchase: 'Закупка',
        sale: 'Продажа',
        withdrawal: 'В кошелёк',
        owner_deposit: 'Из кошелька',
        expense: 'Расход'
    };
    return names[type] || type;
}

function eventTypeLabel(type) {
    const names = {
        purchase: 'Покупка',
        no_purchase: 'Без покупки',
        no_stock: 'Нет товара'
    };
    return names[type] || type || 'Событие';
}

function renderEventList(limit = 20) {
    const rows = Array.isArray(events) ? events : [];
    if (!rows.length) return '<p class="api-muted">Событий пока нет.</p>';

    return rows.slice(0, limit).map(event => `
        <div class="api-event">
            <strong>День ${event.day_number}, ${formatMinutes(event.minute_of_day)} · ${escapeHTML(eventTypeLabel(event.event_type))}</strong>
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
    if (sectionErrors.automation) {
        panel.innerHTML = `
            <h2>✧ Автоматизация закупок</h2>
            <p class="api-error">${escapeHTML(sectionErrors.automation.message)}</p>
            <p class="api-muted">Ожидаемый маршрут: GET /api/stores/{id}/automation/rules</p>
            <div class="api-form"><button data-action="refresh">Повторить загрузку</button></div>
        `;
        return;
    }

    const editing = automationRules.find(item => item.id === editingRuleId);

    panel.innerHTML = `
        <h2>✧ Автоматизация закупок</h2>
        <p class="api-note">Правило проверяется при закрытии лавки и в конце хода времени. Если остаток не выше порога, закупка идёт по закупочной цене выбранного магазина и создаёт обычную операцию. Одно правило не закупает товар дважды за один игровой день.</p>
        <h3>${editing ? 'Изменить правило' : 'Новое правило'}</h3>
        <form class="api-form" data-form="${editing ? 'automation-edit' : 'automation-create'}">
            ${editing ? `<input type="hidden" name="rule_id" value="${editing.id}">` : `
            <label>Товар
                <select name="product_id" required>
                    ${products.map(item => `
                        <option value="${item.id}">${escapeHTML(item.name)} — ${money(item.purchase_price)}</option>
                    `).join('') || '<option value="">Нет товаров</option>'}
                </select>
            </label>`}
            <label>Минимальный остаток<input name="min_quantity" type="number" min="0" value="${editing ? editing.min_quantity : 5}" required></label>
            <label>Закупать штук<input name="reorder_quantity" type="number" min="1" value="${editing ? editing.reorder_quantity : 10}" required></label>
            <button type="submit">${editing ? 'Сохранить правило' : 'Создать правило'}</button>
            ${editing ? '<button type="button" data-action="cancel-rule-edit">Отмена</button>' : ''}
        </form>
        <h3>Правила магазина</h3>
        <div class="api-table-wrap">
        <table>
            <thead>
                <tr>
                    <th>Товар</th>
                    <th>Остаток</th>
                    <th>Порог</th>
                    <th>Заказ</th>
                    <th>Цена закупки</th>
                    <th>Сумма заказа</th>
                    <th>Статус</th>
                    <th></th>
                </tr>
            </thead>
            <tbody>
            ${automationRules.map(rule => `
                <tr>
                    <td>${escapeHTML(rule.product_name)}</td>
                    <td>${rule.current_quantity}</td>
                    <td>${rule.min_quantity}</td>
                    <td>${rule.reorder_quantity}</td>
                    <td>${money(rule.purchase_price)}</td>
                    <td>${money(Number(rule.purchase_price) * Number(rule.reorder_quantity))}</td>
                    <td>${rule.is_active ? 'Включено' : 'Выключено'}</td>
                    <td>
                        <button type="button" data-action="edit-rule" data-rule-id="${rule.id}">Изменить</button>
                        <button type="button" data-action="toggle-rule" data-rule-id="${rule.id}" data-active="${rule.is_active ? '0' : '1'}">${rule.is_active ? 'Выключить' : 'Включить'}</button>
                        <button type="button" data-action="delete-rule" data-rule-id="${rule.id}">Удалить</button>
                    </td>
                </tr>
            `).join('') || '<tr><td colspan="8">Правил пока нет.</td></tr>'}
            </tbody>
        </table>
        </div>
        <h3>История срабатываний</h3>
        ${renderAutomationEvents()}
    `;
}

function renderAutomationEvents() {
    if (!automationEvents.length) {
        return '<p class="api-muted">Автозакупки ещё не срабатывали.</p>';
    }

    return `
        <div class="api-table-wrap">
        <table>
            <thead>
                <tr>
                    <th>День</th>
                    <th>Событие</th>
                    <th>Товар</th>
                    <th>Остаток до</th>
                    <th>Заказ</th>
                    <th>Цена</th>
                    <th>Сумма</th>
                    <th>Касса</th>
                    <th>Операция</th>
                    <th>Сообщение</th>
                </tr>
            </thead>
            <tbody>
            ${automationEvents.map(item => `
                <tr>
                    <td>${item.game_day}</td>
                    <td>${item.event_type === 'purchase_completed' ? 'Закупка выполнена' : 'Недостаточно денег'}</td>
                    <td>${escapeHTML(item.product_name)}</td>
                    <td>${item.stock_before}</td>
                    <td>${item.reorder_quantity}</td>
                    <td>${money(item.unit_price)}</td>
                    <td>${money(item.total_cost)}</td>
                    <td>${money(item.available_cash)}</td>
                    <td>${item.operation_id || '—'}</td>
                    <td>${escapeHTML(item.message)}</td>
                </tr>
            `).join('')}
            </tbody>
        </table>
        </div>
    `;
}

function directionLabel(value) {
    if (value === 'up') return 'Растёт';
    if (value === 'down') return 'Снижается';
    return 'Без изменения';
}

function renderDemand() {
    const items = demandState?.items || [];

    panel.innerHTML = `
        <h2>✧ Адаптация спроса</h2>
        <p class="api-note">${escapeHTML(demandState?.note || 'Коэффициенты влияют только на будущих покупателей и не переписывают прошлые продажи.')}</p>
        <p class="api-muted">Игровой день: ${demandState?.game_day ?? '—'}. Окно анализа: последние ${items[0]?.lookback_days ?? 5} игровых дней. Учитываются только продажи, не закупки и не расходы.</p>
        <div class="api-table-wrap">
        <table>
            <thead>
                <tr>
                    <th>Товар</th>
                    <th>Продажи за период</th>
                    <th>Всего продано</th>
                    <th>Остаток</th>
                    <th>Коэффициент</th>
                    <th>Направление</th>
                    <th>Пояснение</th>
                </tr>
            </thead>
            <tbody>
            ${items.map(item => `
                <tr>
                    <td>${escapeHTML(item.product_name)}</td>
                    <td>${item.units_sold_period} шт. / ${item.sales_count_period} продаж</td>
                    <td>${item.units_sold_total}</td>
                    <td>${item.current_stock}</td>
                    <td>${item.coefficient}</td>
                    <td>${directionLabel(item.direction)}</td>
                    <td>${escapeHTML(item.explanation)}</td>
                </tr>
            `).join('') || '<tr><td colspan="7">Пока нет товаров для адаптации спроса.</td></tr>'}
            </tbody>
        </table>
        </div>
        <p class="api-muted">Диапазон коэффициента: ${items[0] ? `${items[0].min_coefficient}–${items[0].max_coefficient}` : '0.30–2.00'}. Сброс возвращает коэффициенты этого магазина к 1.00 и не трогает историю продаж, кассу и другие точки.</p>
        <div class="api-form">
            <button data-action="refresh">Обновить адаптацию</button>
            <button data-action="reset-demand">Сбросить адаптацию</button>
        </div>
    `;
}

function renderDevelopment() {
    if (!progression) {
        panel.innerHTML = `
            <h2>✧ Развитие</h2>
            <p class="api-error">${escapeHTML(sectionErrors.progression?.message || 'Не удалось загрузить прогресс.')}</p>
            <p class="api-muted">Ожидаемый маршрут: GET /api/stores/{id}/progression</p>
            <div class="api-form"><button data-action="refresh">Повторить загрузку</button></div>
        `;
        return;
    }

    const requirements = (progression.requirements || []).map(item => `
        <div class="api-card">
            ${escapeHTML(item.label)}
            <strong>${item.key === 'revenue' || item.key === 'cash' ? money(item.current) : item.current}
            / ${item.key === 'revenue' || item.key === 'cash' ? money(item.required) : item.required}</strong>
            <span class="api-muted">${item.met ? 'Выполнено' : 'Не выполнено'}</span>
        </div>
    `).join('');

    const blockers = (progression.blockers || []).map(item =>
        `<li>${escapeHTML(item)}</li>`
    ).join('');

    const network = (progression.network_stores || []).map(item => `
        <div class="api-card">
            ${escapeHTML(item.name)}
            <strong>${money(item.cash_balance)}</strong>
            <span class="api-muted">${item.is_headquarters ? 'Головная точка' : 'Филиал'} · ${escapeHTML(item.stage)}</span>
        </div>
    `).join('');

    panel.innerHTML = `
        <h2>✧ Развитие торгового владения</h2>
        <div class="api-grid">
            <div class="api-card">Текущая стадия<strong>${escapeHTML(progression.stage_label)}</strong></div>
            <div class="api-card">Следующая стадия<strong>${escapeHTML(progression.next_stage_label || 'Максимум достигнут')}</strong></div>
            <div class="api-card">Стоимость улучшения<strong>${progression.upgrade_cost ? money(progression.upgrade_cost) : '—'}</strong></div>
            <div class="api-card">Автозакупки<strong>до ${progression.automation_limit}</strong></div>
        </div>
        <h3>Возможности текущей стадии</h3>
        <ul>${(progression.capabilities || []).map(item => `<li>${escapeHTML(item)}</li>`).join('')}</ul>
        ${progression.next_stage ? `
            <h3>Требования перехода</h3>
            <div class="api-grid">${requirements}</div>
            ${blockers ? `<p>Пока перейти нельзя:</p><ul>${blockers}</ul>` : '<p class="api-ok">Все условия выполнены.</p>'}
            <button data-action="upgrade-store" ${progression.can_upgrade ? '' : 'disabled'}>
                ${escapeHTML(progression.upgrade_title || 'Улучшить')}
            </button>
        ` : '<p>Дальнейших улучшений нет.</p>'}
        ${progression.stage === 'chain' || store?.parent_store_id ? `
            <h3>Торговая сеть</h3>
            ${networkFinance ? `
                <div class="api-grid">
                    <div class="api-card">Общая касса<strong>${money(networkFinance.cash_balance)}</strong></div>
                    <div class="api-card">Выручка сети<strong>${money(networkFinance.revenue)}</strong></div>
                    <div class="api-card">Расходы сети<strong>${money(networkFinance.expenses)}</strong></div>
                    <div class="api-card">Прибыль сети<strong>${money(networkFinance.net_profit)}</strong></div>
                </div>
                <p class="api-note">Касса и прибыль считаются отдельно. Операции каждого филиала входят в итог один раз.</p>
                <div class="api-table-wrap">
                <table>
                    <thead><tr><th>Магазин</th><th>Касса</th><th>Выручка</th><th>Продажи</th><th>Прибыль</th><th>Товары</th><th></th></tr></thead>
                    <tbody>
                    ${(networkFinance.branches || []).map(item => `
                        <tr>
                            <td>${escapeHTML(item.name)}</td>
                            <td>${money(item.cash_balance)}</td>
                            <td>${money(item.revenue)}</td>
                            <td>${item.sales_count}</td>
                            <td>${money(item.net_profit)}</td>
                            <td>${item.sku_count}</td>
                            <td><button type="button" data-action="switch-store" data-store-id="${item.store_id}">Открыть</button></td>
                        </tr>
                    `).join('')}
                    </tbody>
                </table>
                </div>
            ` : network}
            ${progression.stage === 'chain' ? `
            <form class="api-form" data-form="open-branch">
                <label>Название точки<input name="name" required maxlength="150" placeholder="Новый филиал"></label>
                <label>Стартовый капитал<input name="initial_capital" type="number" min="0.01" step="0.01" value="1000" required></label>
                <button type="submit">Открыть дополнительный магазин</button>
            </form>
            <p class="api-note">У филиала своя касса, остатки и журнал. Капитал вносится отдельно, не списывается с головной точки.</p>
            ` : ''}
        ` : ''}
        <button data-action="refresh">Обновить прогресс</button>
    `;
}

async function advanceTime(minutes) {
    await request(`/stores/${currentStoreId()}/game/advance`, {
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
        await request(`/stores/${currentStoreId()}/withdrawals`, {
            method: 'POST',
            body: JSON.stringify({ amount: Number(data.get('amount')) })
        });
    } else if (type === 'deposit') {
        await request(`/stores/${currentStoreId()}/deposits`, {
            method: 'POST',
            body: JSON.stringify({ amount: Number(data.get('amount')) })
        });
    } else {
        const payload = {
            product_id: Number(data.get('product_id')),
            quantity: Number(data.get('quantity'))
        };

        const endpoint = type === 'purchase' ? 'purchases' : 'sales';

        await request(`/stores/${currentStoreId()}/${endpoint}`, {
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

        if (action === 'create-clock') {
            await request(`/stores/${currentStoreId()}/game`, { method: 'POST' });
            await loadData();
            render();
            showMessage('Игровые часы созданы. День 1, 08:00.');
            return;
        }

        if (action === 'switch-store') {
            selectedStoreId = Number(button.dataset.storeId);
            localStorage.setItem('skazka-store-id', String(selectedStoreId));
            await loadData();
            render();
            showMessage('Открыт выбранный магазин.');
        }

        if (action === 'edit-product') {
            editingProductId = Number(button.dataset.productId);
            render();
        }

        if (action === 'cancel-product-edit') {
            editingProductId = null;
            render();
        }

        if (action === 'reset-catalog-filters') {
            catalogFilters = { q: '', category: '', sort_by: 'name', sort_dir: 'asc' };
            await loadData();
            render();
            showMessage('Фильтры каталога сброшены.');
        }

        if (action === 'reset-demand') {
            if (!confirm(
                'Сбросить адаптацию спроса этого магазина? '
                + 'Коэффициенты станут 1.00. История продаж, касса и другие магазины не изменятся.'
            )) return;
            const result = await request(`/stores/${currentStoreId()}/demand/reset`, {
                method: 'POST'
            });
            await loadData();
            render();
            showMessage(
                `Адаптация сброшена. Коэффициентов: ${result.reset_count}. `
                + 'Следующий игровой шаг снова начнёт подстройку спроса.'
            );
        }

        if (action === 'refresh') {
            await loadData();
            render();
            showMessage('Данные обновлены.');
        }

        if (action === 'reset-history-filters') {
            historyFilters = { q: '', operation_type: '', date_from: '', date_to: '' };
            await loadData();
            render();
            showMessage('Фильтры журнала сброшены.');
        }

        if (action === 'reset-finance-period') {
            financeDates = { date_from: '', date_to: '' };
            await loadData();
            render();
            showMessage('Показана вся финансовая история.');
        }

        if (action === 'toggle-operation') {
            const operationId = Number(button.dataset.operationId);
            expandedOperationId = expandedOperationId === operationId ? null : operationId;
            render();
        }

        if (action === 'edit-rule') {
            editingRuleId = Number(button.dataset.ruleId);
            render();
        }

        if (action === 'cancel-rule-edit') {
            editingRuleId = null;
            render();
        }

        if (action === 'toggle-rule') {
            const ruleId = Number(button.dataset.ruleId);
            const isActive = button.dataset.active === '1';
            await request(`/stores/${currentStoreId()}/automation/rules/${ruleId}`, {
                method: 'PATCH',
                body: JSON.stringify({ is_active: isActive })
            });
            await loadData();
            render();
            showMessage(isActive ? 'Правило включено.' : 'Правило выключено.');
        }

        if (action === 'delete-rule') {
            const ruleId = Number(button.dataset.ruleId);
            if (!confirm('Удалить правило? История срабатываний сохранится.')) return;
            await request(`/stores/${currentStoreId()}/automation/rules/${ruleId}`, {
                method: 'DELETE'
            });
            if (editingRuleId === ruleId) editingRuleId = null;
            await loadData();
            render();
            showMessage('Правило удалено. История сохранена.');
        }

        if (action === 'upgrade-store') {
            if (!confirm('Оплатить улучшение и перейти на следующую стадию?')) return;
            button.disabled = true;
            const result = await request(`/stores/${currentStoreId()}/progression/upgrade`, {
                method: 'POST'
            });
            await loadData();
            render();
            showMessage(`Стадия обновлена: ${result.stage_label}.`);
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
        if (form.dataset.form === 'history-filters') {
            const data = new FormData(form);
            historyFilters = {
                q: String(data.get('q') || '').trim(),
                operation_type: String(data.get('operation_type') || ''),
                date_from: String(data.get('date_from') || ''),
                date_to: String(data.get('date_to') || '')
            };
            await loadData();
            render();
            showMessage(
                operations.length
                    ? 'Журнал отфильтрован на сервере.'
                    : historyEmptyMessage()
            );
            return;
        }

        if (form.dataset.form === 'finance-period') {
            const data = new FormData(form);
            financeDates = {
                date_from: String(data.get('date_from') || ''),
                date_to: String(data.get('date_to') || '')
            };
            await loadData();
            render();
            showMessage(finance?.period_label || 'Финансовая сводка обновлена.');
            return;
        }

        if (form.dataset.form === 'automation-create') {
            const data = new FormData(form);
            await request(`/stores/${currentStoreId()}/automation/rules`, {
                method: 'POST',
                body: JSON.stringify({
                    product_id: Number(data.get('product_id')),
                    min_quantity: Number(data.get('min_quantity')),
                    reorder_quantity: Number(data.get('reorder_quantity')),
                    is_active: true
                })
            });
            await loadData();
            render();
            showMessage('Правило автоматической закупки создано.');
            return;
        }

        if (form.dataset.form === 'automation-edit') {
            const data = new FormData(form);
            const ruleId = Number(data.get('rule_id'));
            await request(`/stores/${currentStoreId()}/automation/rules/${ruleId}`, {
                method: 'PATCH',
                body: JSON.stringify({
                    min_quantity: Number(data.get('min_quantity')),
                    reorder_quantity: Number(data.get('reorder_quantity'))
                })
            });
            editingRuleId = null;
            await loadData();
            render();
            showMessage('Правило обновлено.');
            return;
        }

        if (form.dataset.form === 'catalog-filters') {
            const data = new FormData(form);
            catalogFilters = {
                q: String(data.get('q') || '').trim(),
                category: String(data.get('category') || ''),
                sort_by: String(data.get('sort_by') || 'name'),
                sort_dir: String(data.get('sort_dir') || 'asc')
            };
            await loadData();
            render();
            showMessage('Каталог отфильтрован.');
            return;
        }

        if (form.dataset.form === 'product-create') {
            const data = new FormData(form);
            await request(`/products${queryString({ store_id: currentStoreId() })}`, {
                method: 'POST',
                body: JSON.stringify({
                    name: String(data.get('name') || '').trim(),
                    category: String(data.get('category') || '').trim(),
                    description: String(data.get('description') || '').trim(),
                    purchase_price: Number(data.get('purchase_price')),
                    selling_price: Number(data.get('selling_price'))
                })
            });
            await loadData();
            render();
            showMessage('Товар создан.');
            return;
        }

        if (form.dataset.form === 'product-edit') {
            const data = new FormData(form);
            const productId = Number(data.get('product_id'));
            await request(`/products/${productId}${queryString({
                store_id: currentStoreId()
            })}`, {
                method: 'PATCH',
                body: JSON.stringify({
                    name: String(data.get('name') || '').trim(),
                    category: String(data.get('category') || '').trim(),
                    description: String(data.get('description') || '').trim(),
                    purchase_price: Number(data.get('purchase_price')),
                    selling_price: Number(data.get('selling_price'))
                })
            });
            editingProductId = null;
            await loadData();
            render();
            showMessage('Товар сохранён. Старые операции не изменены.');
            return;
        }

        if (form.dataset.form === 'open-branch') {
            const data = new FormData(form);
            await request('/stores', {
                method: 'POST',
                body: JSON.stringify({
                    name: String(data.get('name') || '').trim(),
                    initial_capital: Number(data.get('initial_capital')),
                    parent_store_id: currentStoreId()
                })
            });
            await loadData();
            render();
            showMessage('Дополнительный магазин открыт. У него своя касса и склад.');
            return;
        }

        await submitTransaction(form);
    } catch (error) {
        showMessage(error.message, true);
    } finally {
        if (submitButton?.isConnected) submitButton.disabled = false;
    }
});

document.addEventListener('change', async event => {
    const select = event.target.closest('[data-store-switch]');
    if (!select) return;

    selectedStoreId = Number(select.value);
    localStorage.setItem('skazka-store-id', String(selectedStoreId));

    try {
        await loadData();
        render();
        showMessage('Данные выбранного магазина загружены.');
    } catch (error) {
        showMessage(error.message, true);
    }
});

async function startGameInterface() {
    panel.innerHTML = '<h2>Пробуждение торгового королевства...</h2>';

    try {
        await loadData();
        render();
    } catch (error) {
        panel.innerHTML = '<h2>Не удалось подключиться к игровому миру</h2><p class="api-muted">Проверьте, что backend доступен, и обновите страницу.</p>';
        const assortment = $('#status-assortment');
        const eventsNode = $('#status-events');
        if (assortment) {
            assortment.innerHTML = '<p class="right-error">Нет связи с сервером.</p>';
        }
        if (eventsNode) {
            eventsNode.innerHTML = '<p class="right-error">События недоступны, пока нет соединения.</p>';
        }
        showMessage(error.message, true);
    }
}

startGameInterface();
