/* Brand data for the direct-automation emulator (insta/index.html).
   To reuse the emulator for another business: replace this file and ../tokens.css. */
window.BRAND = {
  name: 'Bradford',
  handle: 'nails.minsk.bradford',
  initials: 'B',
  category: 'Студия красоты · маникюр под фильм',
  city: 'Петровщина',
  address: 'Минск, ул. Гурского 45',
  phone: '+375 29 153-01-03',
  phoneTel: '+375291530103',
  rating: '4.8 в Google · 107 отзывов',
  hours: { text: 'ежедневно 10:00-22:00', open: 10, close: 22 },
  masters: ['мастер'],
  masterOnDuty: 'Мастер',
  currency: 'BYN',
  priceNote: 'Цены и список услуг примерные (демо), точные уточняйте у мастера.',

  links: {
    booking: '../site/',
    bot: '../bot/',
    back: '../'
  },

  classes: [
    { t: 'Без покрытия', short: 'Без покр.', keys: ['без покрыт', 'без лака', 'гигиен', 'просто маникюр'] },
    { t: 'С покрытием гель-лак', short: 'С покр.', keys: ['покрыт', 'гель', 'лак', 'шеллак', 'цвет'] }
  ],

  services: [
    { id: 'mani', name: 'Маникюр', short: 'Маникюр', keys: ['маник', 'ногт', 'рук'], p: [35, 60], dur: '1-2 часа' },
    { id: 'pedi', name: 'Педикюр', short: 'Педикюр', keys: ['педик', 'ног', 'стоп'], p: [55, 75], dur: '1,5-2 часа' },
    { id: 'combo', name: 'Маникюр + педикюр', short: 'Маникюр + педикюр', keys: ['комплекс', 'вместе', 'и педик', 'мани-педи'], p: [85, 125], dur: '2,5-3,5 часа' },
    { id: 'recoat', name: 'Снятие + новое покрытие', short: 'Снятие + покрытие', keys: ['снят', 'перекрыт', 'обнов', 'коррекц'], p: [45, 45], dur: '~1,5 часа' }
  ],

  times: ['10:00', '11:30', '13:00', '14:30', '16:00', '17:30', '19:00', '20:00'],

  quick: ['Сколько стоит маникюр?', 'Есть окошко завтра?', 'Где вы находитесь?', 'Фото работ'],

  works: [
    { src: '../img/nails-nude.jpg', cap: 'Маникюр с покрытием, нюдовый оттенок (фото-пример)' },
    { src: '../img/hero.jpg', cap: 'Палитра оттенков (фото-пример)' },
    { src: '../img/coffee.jpg', cap: 'Кофе от мастера, пока идёт фильм (фото-пример)' }
  ],

  story: {
    img: '../img/nails-nude.jpg',
    text: 'Маникюр под любимый фильм 🎬 Выберите кино при записи',
    service: 'mani',
    reply: 'А с покрытием сколько и есть ли окошко на этой неделе?',
    cls: 1
  },

  post: {
    img: '../img/coffee.jpg',
    caption: 'Пока мастер работает, вы смотрите фильм и пьёте кофе ☕🎬 Записывайтесь в директ.',
    likes: 64,
    comments: [{ u: 'demo.client', t: 'Хочу так же с сериалом 😍' }],
    comment: 'цена?',
    service: 'mani'
  },

  demo: {
    start: '23:47',
    client: { name: 'Марина', handle: 'marina.demo', initials: 'М', phone: '+375 29 000-00-01' }
  },

  leads: [
    { name: 'Анна (демо)', handle: 'anna.demo', initials: 'А', src: 'direct', time: '23:12', svc: 'mani', cls: 1, day: 1, at: '17:30',
      phone: '+375 29 000-00-02', status: 'new', quote: 'Есть окошко завтра после работы?' },
    { name: 'Ольга (демо)', handle: 'olga.demo', initials: 'О', src: 'comment', time: '22:16', svc: 'pedi', cls: 1,
      status: 'new', quote: 'цена?', note: 'Получила прайс в директ, пока без записи' },
    { name: 'Катя (демо)', handle: 'katya.demo', initials: 'К', src: 'story', time: '21:34', svc: 'combo', cls: 1, day: 2, at: '13:00',
      phone: '+375 44 000-00-03', status: 'ok', quote: 'Маникюр и педикюр вместе на субботу можно?' },
    { name: 'Юля (демо)', handle: 'julia.demo', initials: 'Ю', src: 'direct', time: '21:08', svc: 'recoat', cls: 1, day: 1, at: '19:00',
      phone: '+375 33 000-00-04', status: 'no', quote: 'Снять и перекрыть завтра вечером?', note: 'Клиентка отменила: перенесла на следующую неделю' }
  ]
};
