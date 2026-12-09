
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.182.0/build/three.module.js';

// --------------------------------------------------
// Основные настройки сцены
// --------------------------------------------------

const container = document.getElementById('game-world');
const loading = document.getElementById('scene-loading');
const statusLabel = document.getElementById('scene-status');

if (!container) {
    throw new Error('Не найден контейнер игровой сцены');
}

const scene = new THREE.Scene();
scene.background = new THREE.Color('#171319');
scene.fog = new THREE.Fog('#171319', 22, 42);

const camera = new THREE.OrthographicCamera(
    -10, 10, 7.5, -7.5, 0.1, 100
);

camera.position.set(13, 15, 17);
camera.lookAt(0, 1, 0);

const renderer = new THREE.WebGLRenderer({
    antialias: true,
    alpha: false
});

renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.25;

container.appendChild(renderer.domElement);

// --------------------------------------------------
// Материалы
// --------------------------------------------------

const materials = {
    floor: new THREE.MeshStandardMaterial({
        color: '#76513a',
        roughness: 0.85
    }),
    wood: new THREE.MeshStandardMaterial({
        color: '#68402b',
        roughness: 0.8
    }),
    darkWood: new THREE.MeshStandardMaterial({
        color: '#39231e',
        roughness: 0.8
    }),
    woodLight: new THREE.MeshStandardMaterial({
        color: '#a47748',
        roughness: 0.72
    }),
    stone: new THREE.MeshStandardMaterial({
        color: '#625456',
        roughness: 1
    }),
    stoneLight: new THREE.MeshStandardMaterial({
        color: '#817071',
        roughness: 1
    }),
    bronze: new THREE.MeshStandardMaterial({
        color: '#9b713b',
        metalness: 0.65,
        roughness: 0.35
    }),
    emerald: new THREE.MeshStandardMaterial({
        color: '#24513e',
        roughness: 0.65
    }),
    burgundy: new THREE.MeshStandardMaterial({
        color: '#632b3a',
        roughness: 0.7
    }),
    glass: new THREE.MeshPhysicalMaterial({
        color: '#6cae91',
        transparent: true,
        opacity: 0.78,
        roughness: 0.15,
        metalness: 0.05
    }),
    potionRed: new THREE.MeshStandardMaterial({
        color: '#a82f49',
        emissive: '#4b071b',
        emissiveIntensity: 0.35
    }),
    potionBlue: new THREE.MeshStandardMaterial({
        color: '#397cbb',
        emissive: '#092e58',
        emissiveIntensity: 0.4
    }),
    potionGreen: new THREE.MeshStandardMaterial({
        color: '#56a65b',
        emissive: '#153c13',
        emissiveIntensity: 0.35
    }),
    cloth: new THREE.MeshStandardMaterial({
        color: '#743644',
        roughness: 1
    }),
    skin: new THREE.MeshStandardMaterial({
        color: '#d3a47e',
        roughness: 0.9
    }),
    black: new THREE.MeshStandardMaterial({
        color: '#211b20',
        roughness: 0.95
    })
};

// --------------------------------------------------
// Свет
// --------------------------------------------------

const ambientLight = new THREE.HemisphereLight(
    '#d8c8a9',
    '#38252b',
    2.0
);
scene.add(ambientLight);

const mainLight = new THREE.DirectionalLight('#ffe0ad', 3.0);
mainLight.position.set(5, 13, 8);
mainLight.castShadow = true;
mainLight.shadow.mapSize.set(2048, 2048);
mainLight.shadow.camera.left = -12;
mainLight.shadow.camera.right = 12;
mainLight.shadow.camera.top = 12;
mainLight.shadow.camera.bottom = -12;
mainLight.shadow.bias = -0.0004;
scene.add(mainLight);

const warmLight = new THREE.PointLight('#ffad58', 55, 13);
warmLight.position.set(-2.5, 3.3, -1.5);
scene.add(warmLight);

const greenLight = new THREE.PointLight('#6dba88', 22, 7);
greenLight.position.set(4, 2.5, -2);
scene.add(greenLight);

// --------------------------------------------------
// Вспомогательные функции
// --------------------------------------------------

function addBox(parent, width, height, depth, material, x, y, z) {
    const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(width, height, depth),
        material
    );

    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    parent.add(mesh);

    return mesh;
}

function addCylinder(
    parent,
    radiusTop,
    radiusBottom,
    height,
    material,
    x,
    y,
    z,
    segments = 16
) {
    const mesh = new THREE.Mesh(
        new THREE.CylinderGeometry(
            radiusTop,
            radiusBottom,
            height,
            segments
        ),
        material
    );

    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    parent.add(mesh);

    return mesh;
}

function addSphere(parent, radius, material, x, y, z) {
    const mesh = new THREE.Mesh(
        new THREE.SphereGeometry(radius, 16, 12),
        material
    );

    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    parent.add(mesh);

    return mesh;
}

// --------------------------------------------------
// Основание и деревянный пол
// --------------------------------------------------

const floorBase = addBox(
    scene, 14, 0.35, 10,
    materials.darkWood,
    0, -0.22, 0
);

const floorGroup = new THREE.Group();
scene.add(floorGroup);

for (let row = 0; row < 10; row++) {
    for (let column = 0; column < 7; column++) {
        const plank = addBox(
            floorGroup,
            1.96,
            0.055,
            0.94,
            row % 2 === 0 ? materials.floor : materials.wood,
            -6 + column * 2 + 0.02,
            -0.015,
            -4.5 + row
        );

        plank.rotation.y = 0;
    }
}

// Декоративные балки по краям пола
addBox(scene, 14.2, 0.16, 0.2, materials.darkWood, 0, 0.02, 4.9);
addBox(scene, 14.2, 0.16, 0.2, materials.darkWood, 0, 0.02, -4.9);
addBox(scene, 0.2, 0.16, 10, materials.darkWood, -6.9, 0.02, 0);
addBox(scene, 0.2, 0.16, 10, materials.darkWood, 6.9, 0.02, 0);

// --------------------------------------------------
// Каменные стены
// --------------------------------------------------

const wallGroup = new THREE.Group();
scene.add(wallGroup);

// Задняя стена
addBox(wallGroup, 14, 4.2, 0.42, materials.stone, 0, 2.05, -5);

// Левая стена
addBox(wallGroup, 0.42, 4.2, 10, materials.stone, -7, 2.05, 0);

// Каменные блоки задней стены
for (let row = 0; row < 4; row++) {
    for (let column = 0; column < 7; column++) {
        const offset = row % 2 === 0 ? 0 : 0.5;

        addBox(
            wallGroup,
            1.85,
            0.85,
            0.12,
            row % 2 === 0 ? materials.stoneLight : materials.stone,
            -6 + column * 2 + offset,
            0.65 + row * 0.95,
            -4.76
        );
    }
}

// Каменные блоки левой стены
for (let row = 0; row < 4; row++) {
    for (let column = 0; column < 5; column++) {
        addBox(
            wallGroup,
            0.12,
            0.85,
            1.85,
            row % 2 === 0 ? materials.stoneLight : materials.stone,
            -6.76,
            0.65 + row * 0.95,
            -4 + column * 2
        );
    }
}

// Верхние деревянные балки
addBox(wallGroup, 14.3, 0.28, 0.38, materials.darkWood, 0, 4.15, -4.8);
addBox(wallGroup, 0.38, 0.28, 10.2, materials.darkWood, -6.8, 4.15, 0);

// --------------------------------------------------
// Деревянные стеллажи
// --------------------------------------------------

function createShelf(x, z, rotation = 0) {
    const shelf = new THREE.Group();
    shelf.position.set(x, 0, z);
    shelf.rotation.y = rotation;
    scene.add(shelf);

    addBox(shelf, 3.5, 2.8, 0.35, materials.darkWood, 0, 1.4, 0);

    for (const y of [0.35, 1.15, 1.95, 2.72]) {
        addBox(
            shelf, 3.8, 0.14, 0.85,
            materials.woodLight, 0, y, 0.3
        );
    }

    for (const xOffset of [-1.72, 1.72]) {
        addBox(
            shelf, 0.15, 2.8, 0.75,
            materials.wood, xOffset, 1.4, 0.25
        );
    }

    for (const xOffset of [-0.85, 0, 0.85]) {
        addBox(
            shelf, 0.12, 2.5, 0.55,
            materials.wood, xOffset, 1.35, 0.25
        );
    }

    return shelf;
}

createShelf(-3.9, -4.25, 0);
createShelf(0.2, -4.25, 0);
createShelf(-6.25, -1.4, Math.PI / 2);

// --------------------------------------------------
// Зелья и товары на полках
// --------------------------------------------------

function createPotion(parent, x, y, z, material) {
    const bottle = new THREE.Group();
    bottle.position.set(x, y, z);
    parent.add(bottle);

    addCylinder(
        bottle, 0.13, 0.17, 0.34,
        materials.glass, 0, 0.17, 0
    );

    addSphere(
        bottle, 0.16, material, 0, 0.19, 0
    );

    addCylinder(
        bottle, 0.065, 0.065, 0.12,
        materials.bronze, 0, 0.42, 0
    );

    addCylinder(
        bottle, 0.085, 0.085, 0.08,
        materials.darkWood, 0, 0.51, 0
    );

    return bottle;
}

const potionColors = [
    materials.potionRed,
    materials.potionBlue,
    materials.potionGreen
];

const shelfPositions = [
    [-3.9, -4.25],
    [0.2, -4.25]
];

for (const [shelfX, shelfZ] of shelfPositions) {
    for (let row = 0; row < 3; row++) {
        for (let column = 0; column < 4; column++) {
            const x = shelfX - 1.25 + column * 0.82;
            const y = 0.45 + row * 0.8;
            const z = shelfZ + 0.28;

            createPotion(
                scene,
                x,
                y,
                z,
                potionColors[(row + column) % potionColors.length]
            );
        }
    }
}

// --------------------------------------------------
// Главный прилавок
// --------------------------------------------------

const counter = new THREE.Group();
counter.position.set(1.5, 0, 1.1);
scene.add(counter);

addBox(counter, 4.2, 1.35, 1.25, materials.wood, 0, 0.68, 0);
addBox(counter, 4.45, 0.16, 1.48, materials.woodLight, 0, 1.42, 0);
addBox(counter, 4.1, 0.12, 1.28, materials.darkWood, 0, 0.12, 0);

// Декоративные бронзовые полосы
for (const x of [-1.9, 1.9]) {
    addBox(counter, 0.07, 1.15, 1.27, materials.bronze, x, 0.68, 0.02);
}

// Зелья на прилавке
createPotion(counter, -1.1, 1.55, 0.15, materials.potionRed);
createPotion(counter, -0.55, 1.55, 0.15, materials.potionBlue);
createPotion(counter, 0.05, 1.55, 0.15, materials.potionGreen);

// Кассовая книга
addBox(
    counter, 0.65, 0.12, 0.55,
    materials.burgundy, 1.2, 1.58, 0.15
);

// --------------------------------------------------
// Ковёр
// --------------------------------------------------

const rug = new THREE.Group();
rug.position.set(-1.5, 0.045, 2.7);
scene.add(rug);

const rugBase = addBox(
    rug, 3.6, 0.045, 2.1,
    materials.burgundy, 0, 0, 0
);

const rugCenter = addBox(
    rug, 2.8, 0.012, 1.35,
    materials.emerald, 0, 0.03, 0
);

addBox(rug, 3.2, 0.02, 0.08, materials.bronze, 0, 0.04, -0.85);
addBox(rug, 3.2, 0.02, 0.08, materials.bronze, 0, 0.04, 0.85);
addBox(rug, 0.08, 0.02, 1.65, materials.bronze, -1.5, 0.04, 0);
addBox(rug, 0.08, 0.02, 1.65, materials.bronze, 1.5, 0.04, 0);

// --------------------------------------------------
// Бочки
// --------------------------------------------------

function createBarrel(x, z) {
    const barrel = new THREE.Group();
    barrel.position.set(x, 0, z);
    scene.add(barrel);

    addCylinder(
        barrel, 0.45, 0.5, 1.15,
        materials.wood, 0, 0.58, 0
    );

    for (const y of [0.18, 0.55, 0.95]) {
        const ring = addCylinder(
            barrel, 0.49, 0.49, 0.09,
            materials.bronze, 0, y, 0
        );
    }

    addCylinder(
        barrel, 0.42, 0.42, 0.08,
        materials.darkWood, 0, 1.18, 0
    );
}

createBarrel(5.5, -3.8);
createBarrel(5.7, -2.5);
createBarrel(-5.4, 3.5);

// --------------------------------------------------
// Светильники
// --------------------------------------------------

function createLantern(x, y, z) {
    const lantern = new THREE.Group();
    lantern.position.set(x, y, z);
    scene.add(lantern);

    addBox(
        lantern, 0.3, 0.38, 0.3,
        materials.darkWood, 0, 0, 0
    );

    addBox(
        lantern, 0.36, 0.07, 0.36,
        materials.bronze, 0, 0.22, 0
    );

    addBox(
        lantern, 0.36, 0.07, 0.36,
        materials.bronze, 0, -0.22, 0
    );

    const flame = new THREE.PointLight('#ffad57', 18, 6);
    flame.position.set(0, -0.05, 0);
    lantern.add(flame);

    const glow = addSphere(
        lantern, 0.09,
        new THREE.MeshBasicMaterial({ color: '#ffd17c' }),
        0, 0, 0
    );

    return { lantern, flame, glow };
}

const lanterns = [
    createLantern(-2.5, 3.35, -4.3),
    createLantern(3.1, 3.35, -4.3),
    createLantern(-6.3, 3.1, 1.5)
];

// --------------------------------------------------
// Табличка над прилавком
// --------------------------------------------------

function createSignTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 180;

    const context = canvas.getContext('2d');

    context.fillStyle = '#382126';
    context.fillRect(0, 0, 512, 180);

    context.strokeStyle = '#c49b5b';
    context.lineWidth = 9;
    context.strokeRect(8, 8, 496, 164);

    context.strokeStyle = '#6f4a35';
    context.lineWidth = 3;
    context.strokeRect(20, 20, 472, 140);

    context.fillStyle = '#e0c58e';
    context.textAlign = 'center';
    context.font = 'bold 58px Georgia';
    context.fillText('СКАЗКА', 256, 91);

    context.font = '24px Georgia';
    context.fillText('МАГИЧЕСКАЯ ЛАВКА', 256, 132);

    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;

    return texture;
}

const sign = new THREE.Mesh(
    new THREE.BoxGeometry(3.4, 1.2, 0.15),
    [
        materials.darkWood,
        materials.darkWood,
        materials.darkWood,
        materials.darkWood,
        new THREE.MeshStandardMaterial({
            map: createSignTexture(),
            roughness: 0.8
        }),
        materials.darkWood
    ]
);

sign.position.set(-1.5, 3.05, -4.55);
scene.add(sign);

// --------------------------------------------------
// Персонажи
// --------------------------------------------------

function createCharacter(x, z, clothesMaterial, isCustomer = false) {
    const character = new THREE.Group();
    character.position.set(x, 0, z);
    scene.add(character);

    const body = addCylinder(
        character, 0.22, 0.3, 0.85,
        clothesMaterial, 0, 1.05, 0, 12
    );

    const head = addSphere(
        character, 0.23, materials.skin, 0, 1.67, 0
    );

    const hood = addSphere(
        character, 0.25,
        isCustomer ? materials.black : materials.emerald,
        0, 1.78, -0.02
    );

    // Лицо оставляем открытым
    hood.scale.set(1.05, 0.65, 1.05);

    addBox(
        character, 0.48, 0.12, 0.48,
        materials.darkWood, 0, 0.15, 0
    );

    // Руки
    for (const side of [-1, 1]) {
        const arm = addCylinder(
            character, 0.09, 0.12, 0.62,
            clothesMaterial,
            side * 0.29, 1.12, 0,
            10
        );

        arm.rotation.z = side * -0.22;
    }

    if (!isCustomer) {
        addBox(
            character, 0.12, 0.42, 0.12,
            materials.bronze, 0.22, 1.25, 0.12
        );
    }

    return character;
}

const merchant = createCharacter(
    4.2, 1.5, materials.emerald, false
);

const customerOne = createCharacter(
    -1.4, -0.3, materials.burgundy, true
);

const customerTwo = createCharacter(
    4.7, 3.4, materials.woodLight, true
);

// --------------------------------------------------
// Декоративные детали
// --------------------------------------------------

// Столик у стены
addCylinder(scene, 0.55, 0.6, 0.15, materials.woodLight, -5.2, 0.85, -0.7);
addCylinder(scene, 0.1, 0.12, 0.85, materials.darkWood, -5.2, 0.42, -0.7);

// Книги на столе
addBox(scene, 0.5, 0.12, 0.35, materials.burgundy, -5.3, 1.02, -0.7);
addBox(scene, 0.42, 0.1, 0.3, materials.emerald, -5.2, 1.13, -0.7);

// Декоративные колонны
for (const x of [-6.6, 6.6]) {
    addBox(scene, 0.22, 3.8, 0.22, materials.darkWood, x, 1.9, -4.65);
    addBox(scene, 0.42, 0.18, 0.42, materials.bronze, x, 3.8, -4.65);
}

// --------------------------------------------------
// Адаптация камеры к размеру окна
// --------------------------------------------------

function resizeScene() {
    const width = container.clientWidth;
    const height = container.clientHeight;

    if (!width || !height) return;

    const aspect = width / height;
    const viewSize = 9.5;

    camera.left = -viewSize * aspect / 2;
    camera.right = viewSize * aspect / 2;
    camera.top = viewSize / 2;
    camera.bottom = -viewSize / 2;

    camera.updateProjectionMatrix();
    renderer.setSize(width, height);
}

const resizeObserver = new ResizeObserver(resizeScene);
resizeObserver.observe(container);
resizeScene();

// --------------------------------------------------
// Навигация интерфейса
// --------------------------------------------------

const sections = {
    shop: {
        title: 'Старая лавка',
        description: 'Добро пожаловать в ваше первое торговое владение'
    },
    inventory: {
        title: 'Склад и товары',
        description: 'Здесь будет управление ассортиментом и остатками'
    },
    suppliers: {
        title: 'Поставщики и закупки',
        description: 'Здесь можно будет пополнять запасы вашей лавки'
    },
    finance: {
        title: 'Казна и финансы',
        description: 'Доходы, расходы, прибыль и деньги владельца'
    },
    history: {
        title: 'История операций',
        description: 'Полный журнал торговых операций'
    },
    automation: {
        title: 'Автоматизация',
        description: 'Настройка автоматических заказов и правил торговли'
    },
    development: {
        title: 'Развитие владения',
        description: 'Путь от маленького ларька до торговой сети'
    }
};

function selectSection(sectionName) {
    const section = sections[sectionName];
    if (!section) return;

    document.querySelectorAll('.nav-button').forEach(button => {
        button.classList.toggle(
            'active',
            button.dataset.section === sectionName
        );
    });

    document.getElementById('section-title').textContent = section.title;
    document.getElementById('section-description').textContent =
        section.description;
}

document.querySelectorAll('[data-section]').forEach(button => {
    button.addEventListener('click', () => {
        selectSection(button.dataset.section);
    });
});

// --------------------------------------------------
// Анимация сцены
// --------------------------------------------------

const clock = new THREE.Clock();

function animate() {
    requestAnimationFrame(animate);

    const elapsed = clock.getElapsedTime();

    // Лёгкое мерцание огней
    lanterns.forEach((item, index) => {
        const flicker = Math.sin(elapsed * 4 + index * 2) * 1.5;
        item.flame.intensity = 18 + flicker;
        item.glow.scale.setScalar(
            1 + Math.sin(elapsed * 5 + index) * 0.06
        );
    });

    // Персонажи слегка двигаются, оставаясь на своих местах
    merchant.position.y = Math.sin(elapsed * 1.5) * 0.025;
    customerOne.position.y = Math.sin(elapsed * 1.8 + 1) * 0.02;
    customerTwo.position.y = Math.sin(elapsed * 1.4 + 2) * 0.02;

    renderer.render(scene, camera);
}

animate();

// --------------------------------------------------
// Завершение загрузки
// --------------------------------------------------

loading.style.display = 'none';
statusLabel.textContent = 'Сцена загружена';

console.log('Магазин Сказка: 3D-сцена успешно создана');
