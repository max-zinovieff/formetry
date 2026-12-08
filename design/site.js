const query = document.querySelector('#query');
const cards = [...document.querySelectorAll('.cards article')];
const topics = [...document.querySelectorAll('[data-topic]')];
const clear = document.querySelector('.clear');
const form = document.querySelector('.filter');
let activeTopic = '';

function filterArticles() {
  const words = query.value.toLowerCase().trim().split(/\s+/);
  const count = cards.filter(card => {
    const categories = card.dataset.category.split('|');
    const searchable = (card.textContent + ' ' + categories.join(' ')).toLowerCase();
    const matches = (!activeTopic || categories.includes(activeTopic))
      && words.every(word => searchable.includes(word));
    card.hidden = !matches;
    return matches;
  }).length;

  topics.forEach(topic => {
    if (topic.dataset.topic === activeTopic) topic.setAttribute('aria-current', 'true');
    else topic.removeAttribute('aria-current');
  });
  clear.hidden = !activeTopic;
  document.querySelector('#empty').hidden = count !== 0;
  document.querySelector('#results').textContent = count + (count === 1 ? ' guide found' : ' guides found');
}

topics.forEach(topic => topic.addEventListener('click', () => {
  activeTopic = topic.dataset.topic;
  query.value = '';
  filterArticles();
}));
clear.addEventListener('click', () => {
  activeTopic = '';
  filterArticles();
  query.focus();
});
query.addEventListener('input', filterArticles);
form.addEventListener('submit', event => event.preventDefault());
document.querySelector('.search-link').addEventListener('click', () => {
  activeTopic = '';
  filterArticles();
  query.focus({ preventScroll: true });
});
