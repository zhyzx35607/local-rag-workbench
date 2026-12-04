const studyElements = {
  collection: document.querySelector('#collection-select'),
  panel: document.querySelector('#study-cards-view'),
  createView: document.querySelector('#study-card-create-view'),
  deckView: document.querySelector('#study-card-deck-view'),
  topic: document.querySelector('#study-card-topic'),
  count: document.querySelector('#study-card-count'),
  form: document.querySelector('#study-card-form'),
  sources: document.querySelector('#study-card-source-list'),
  refreshSources: document.querySelector('#study-card-refresh-sources'),
  buildButton: document.querySelector('#study-card-build-button'),
  feedback: document.querySelector('#study-card-feedback'),
  decks: document.querySelector('#study-card-decks'),
  refreshDecks: document.querySelector('#study-card-refresh-decks'),
  deckTitle: document.querySelector('#study-card-deck-title'),
  deckMeta: document.querySelector('#study-card-deck-meta'),
  deckFeedback: document.querySelector('#study-card-deck-feedback'),
  list: document.querySelector('#study-card-list'),
  back: document.querySelector('#study-card-back'),
  exportTsv: document.querySelector('#study-card-export-tsv'),
  exportMarkdown: document.querySelector('#study-card-export-markdown'),
};

let studyCollection = localStorage.getItem('local-rag-current-collection') || 'default';
let studyDocuments = [];
let currentDeck = null;
const cardSaveQueues = new Map();

function studyNode(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function selectedKey() {
  return `local-rag-study-sources:${studyCollection}`;
}

async function studyRequest(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.detail || payload.error || `Request failed (${response.status})`);
  return payload;
}

function showStudyFeedback(element, message, kind = 'success') {
  element.textContent = message;
  element.dataset.kind = kind;
  element.hidden = !message;
}

function chosenDocuments() {
  return [...studyElements.sources.querySelectorAll('input[type="checkbox"]:checked')]
    .map((input) => Number(input.value));
}

function renderStudySources() {
  if (!studyDocuments.length) {
    studyElements.sources.replaceChildren(studyNode('p', 'faq-muted', 'No indexed documents in this collection yet.'));
    return;
  }
  let saved = null;
  try {
    const raw = localStorage.getItem(selectedKey());
    saved = raw ? JSON.parse(raw).map(Number) : null;
  } catch {
    saved = null;
  }
  studyElements.sources.replaceChildren(...studyDocuments.map((sourceDocument) => {
    const label = studyNode('label', 'faq-source-option');
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.value = String(sourceDocument.id);
    checkbox.checked = saved === null || saved.includes(Number(sourceDocument.id));
    checkbox.addEventListener('change', () => {
      localStorage.setItem(selectedKey(), JSON.stringify(chosenDocuments()));
    });
    label.append(checkbox, studyNode('span', '', sourceDocument.title));
    return label;
  }));
}

async function refreshStudySources() {
  studyElements.sources.replaceChildren(studyNode('p', 'faq-muted', 'Loading documents…'));
  try {
    const payload = await studyRequest(`/api/documents?collection=${encodeURIComponent(studyCollection)}`);
    studyDocuments = payload.documents || [];
    renderStudySources();
  } catch (error) {
    studyElements.sources.replaceChildren(studyNode('p', 'faq-muted', error.message));
  }
}

function sourceLink(source) {
  const link = studyNode('a', 'study-card-source-link');
  link.href = source.url || `/source/${encodeURIComponent(source.id)}?collection=${encodeURIComponent(studyCollection)}`;
  link.target = '_blank';
  link.rel = 'noreferrer';
  link.append(
    studyNode('strong', '', source.title || source.document || 'Source document'),
    studyNode('span', '', source.location || 'Source passage'),
    studyNode('span', '', source.excerpt || 'Open the supporting passage.'),
  );
  return link;
}

function updateDeckMeta() {
  if (!currentDeck) return;
  const kept = currentDeck.cards.filter((card) => card.status === 'kept').length;
  studyElements.deckMeta.textContent = `${currentDeck.cards.length} cards · ${kept} kept · Changes save automatically`;
}

function renderStudyDeck() {
  if (!currentDeck) return;
  studyElements.createView.hidden = true;
  studyElements.deckView.hidden = false;
  studyElements.deckTitle.textContent = currentDeck.topic;
  updateDeckMeta();
  studyElements.list.replaceChildren(...currentDeck.cards.map((card, index) => {
    const article = studyNode('article', 'study-card');
    article.dataset.status = card.status || 'kept';
    const topline = studyNode('div', 'study-card-topline');
    const state = studyNode('span', 'study-card-state', card.status === 'discarded' ? 'Discarded' : 'Kept');
    topline.append(studyNode('span', 'study-card-index', `Card ${index + 1}`), state);

    const questionLabel = studyNode('label', 'study-card-question', 'Question');
    const question = document.createElement('input');
    question.type = 'text';
    question.maxLength = 2000;
    question.value = card.question;
    question.setAttribute('aria-label', `Question for card ${index + 1}`);
    question.addEventListener('change', () => saveCard(card, article, question, answer));
    questionLabel.append(question);

    const answerArea = studyNode('section', 'study-card-answer');
    answerArea.hidden = true;
    const answer = document.createElement('textarea');
    answer.rows = 3;
    answer.maxLength = 10000;
    answer.value = card.answer;
    answer.setAttribute('aria-label', `Answer for card ${index + 1}`);
    answer.addEventListener('change', () => saveCard(card, article, question, answer));
    answerArea.append(answer);
    if (card.sources?.length) {
      const links = studyNode('div', 'study-card-sources');
      card.sources.forEach((source) => links.append(sourceLink(source)));
      answerArea.append(links);
    }

    const actions = studyNode('div', 'study-card-actions');
    const reveal = studyNode('button', 'button button-outline', 'Reveal answer');
    reveal.type = 'button';
    reveal.setAttribute('aria-expanded', 'false');
    reveal.addEventListener('click', () => {
      answerArea.hidden = !answerArea.hidden;
      reveal.textContent = answerArea.hidden ? 'Reveal answer' : 'Hide answer';
      reveal.setAttribute('aria-expanded', String(!answerArea.hidden));
    });
    const keep = studyNode('button', 'button button-outline', 'Keep');
    keep.type = 'button';
    keep.classList.toggle('is-selected', article.dataset.status === 'kept');
    keep.addEventListener('click', () => saveCard(card, article, question, answer, 'kept'));
    const discard = studyNode('button', 'button button-outline', 'Discard');
    discard.type = 'button';
    discard.classList.toggle('is-selected', article.dataset.status === 'discarded');
    discard.addEventListener('click', () => saveCard(card, article, question, answer, 'discarded'));
    const saveState = studyNode('span', 'study-card-save-state', 'Saved');
    saveState.dataset.state = 'saved';
    actions.append(reveal, keep, discard, saveState);

    article.append(topline, questionLabel, answerArea, actions);
    return article;
  }));
}

async function saveCard(card, article, question, answer, status = article.dataset.status) {
  const deckId = currentDeck?.id;
  if (!deckId) return;
  const saveState = article.querySelector('.study-card-save-state');
  showStudyFeedback(studyElements.deckFeedback, '');
  saveState.textContent = 'Saving…';
  saveState.dataset.state = 'saving';
  article.dataset.status = status;
  article.querySelector('.study-card-state').textContent = status === 'discarded' ? 'Discarded' : 'Kept';
  article.querySelectorAll('.study-card-actions .button').forEach((button) => {
    if (button.textContent === 'Keep') button.classList.toggle('is-selected', status === 'kept');
    if (button.textContent === 'Discard') button.classList.toggle('is-selected', status === 'discarded');
  });
  const body = { question: question.value, answer: answer.value, status };
  const previous = cardSaveQueues.get(card.id) || Promise.resolve();
  const pending = previous.catch(() => {}).then(async () => {
    const deck = await studyRequest(
      `/api/study-cards/${encodeURIComponent(deckId)}/cards/${encodeURIComponent(card.id)}?collection=${encodeURIComponent(studyCollection)}`,
      { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
    );
    if (currentDeck?.id === deckId) currentDeck = deck;
    card.question = body.question;
    card.answer = body.answer;
    card.status = body.status;
    saveState.textContent = 'Saved';
    saveState.dataset.state = 'saved';
    updateDeckMeta();
  }).catch((error) => {
    saveState.textContent = 'Retry save';
    saveState.dataset.state = 'error';
    showStudyFeedback(studyElements.deckFeedback, error.message, 'error');
  });
  cardSaveQueues.set(card.id, pending);
  await pending;
}

async function loadDeck(deckId) {
  try {
    currentDeck = await studyRequest(`/api/study-cards/${encodeURIComponent(deckId)}?collection=${encodeURIComponent(studyCollection)}`);
    showStudyFeedback(studyElements.deckFeedback, '');
    renderStudyDeck();
  } catch (error) {
    showStudyFeedback(studyElements.feedback, error.message, 'error');
  }
}

async function refreshStudyDecks() {
  studyElements.decks.replaceChildren(studyNode('p', 'faq-muted', 'Loading saved decks…'));
  try {
    const payload = await studyRequest(`/api/study-cards?collection=${encodeURIComponent(studyCollection)}`);
    const decks = payload.decks || [];
    if (!decks.length) {
      studyElements.decks.replaceChildren(studyNode('p', 'faq-muted', 'No saved decks yet. Generate one from selected documents above.'));
      return;
    }
    studyElements.decks.replaceChildren(...decks.map((deck) => {
      const row = studyNode('div', 'study-deck-row');
      const open = studyNode('button', 'study-deck-open');
      open.type = 'button';
      open.append(studyNode('strong', '', deck.topic), studyNode('span', '', `Updated ${deck.updated_at}`));
      open.addEventListener('click', () => loadDeck(deck.id));
      row.append(open, studyNode('span', 'study-deck-count', `${deck.cards} cards`));
      return row;
    }));
  } catch (error) {
    studyElements.decks.replaceChildren(studyNode('p', 'faq-muted', error.message));
  }
}

function showDeckList() {
  currentDeck = null;
  studyElements.deckView.hidden = true;
  studyElements.createView.hidden = false;
  refreshStudyDecks();
}

async function exportStudyDeck(format) {
  if (!currentDeck) return;
  try {
    await Promise.all([...cardSaveQueues.values()]);
    const payload = await studyRequest(
      `/api/study-cards/${encodeURIComponent(currentDeck.id)}/export?collection=${encodeURIComponent(studyCollection)}&format=${encodeURIComponent(format)}`,
    );
    const file = new Blob([payload.content], { type: payload.content_type || 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(file);
    const link = studyNode('a');
    link.href = url;
    link.download = payload.filename || `study-deck.${format === 'tsv' ? 'txt' : 'md'}`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    showStudyFeedback(studyElements.deckFeedback, `Downloaded ${format === 'tsv' ? 'Anki TSV' : 'Markdown'}.`);
  } catch (error) {
    showStudyFeedback(studyElements.deckFeedback, error.message, 'error');
  }
}

studyElements.form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const documents = chosenDocuments();
  if (!documents.length) {
    showStudyFeedback(studyElements.feedback, 'Select at least one source document.', 'error');
    return;
  }
  studyElements.buildButton.disabled = true;
  studyElements.buildButton.querySelector('span').textContent = 'Generating…';
  showStudyFeedback(studyElements.feedback, 'Finding passages and generating source-linked cards…');
  try {
    const deck = await studyRequest('/api/study-cards', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        collection: studyCollection,
        topic: studyElements.topic.value,
        documents,
        count: Number(studyElements.count.value),
      }),
    });
    currentDeck = deck;
    showStudyFeedback(studyElements.feedback, `Saved a deck with ${deck.cards.length} cards.`);
    renderStudyDeck();
  } catch (error) {
    showStudyFeedback(studyElements.feedback, error.message, 'error');
  } finally {
    studyElements.buildButton.disabled = false;
    studyElements.buildButton.querySelector('span').textContent = 'Generate deck';
  }
});

studyElements.refreshSources.addEventListener('click', refreshStudySources);
studyElements.refreshDecks.addEventListener('click', refreshStudyDecks);
studyElements.back.addEventListener('click', showDeckList);
studyElements.exportTsv.addEventListener('click', () => exportStudyDeck('tsv'));
studyElements.exportMarkdown.addEventListener('click', () => exportStudyDeck('markdown'));
window.addEventListener('studycardsview', () => {
  refreshStudySources();
  refreshStudyDecks();
});
window.addEventListener('collectionchange', (event) => {
  studyCollection = event.detail?.collection || studyElements.collection.value || 'default';
  currentDeck = null;
  studyElements.deckView.hidden = true;
  studyElements.createView.hidden = false;
  refreshStudySources();
  refreshStudyDecks();
});

refreshStudySources();
refreshStudyDecks();
