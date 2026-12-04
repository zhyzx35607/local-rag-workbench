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
  startPractice: document.querySelector('#study-card-start-practice'),
  practice: document.querySelector('#study-card-practice'),
  practiceTitle: document.querySelector('#study-card-practice-title'),
  practiceProgress: document.querySelector('#study-card-practice-progress'),
  progressBar: document.querySelector('#study-card-progress'),
  practiceCard: document.querySelector('#study-card-practice-card'),
  practiceComplete: document.querySelector('#study-card-practice-complete'),
  practiceSummary: document.querySelector('#study-card-practice-summary'),
  practiceAgain: document.querySelector('#study-card-practice-again'),
  editDeck: document.querySelector('#study-card-edit-deck'),
  exportTsv: document.querySelector('#study-card-export-tsv'),
  exportMarkdown: document.querySelector('#study-card-export-markdown'),
};

let studyCollection = localStorage.getItem('local-rag-current-collection') || 'default';
let studyDocuments = [];
let currentDeck = null;
let practiceSession = null;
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

function cardStatusLabel(status) {
  if (status === 'discarded') return 'Discarded';
  if (status === 'known') return 'Known';
  if (status === 'again') return 'Again';
  return 'Kept';
}

function updateDeckMeta() {
  if (!currentDeck) return;
  const active = currentDeck.cards.filter((card) => card.status !== 'discarded');
  const known = active.filter((card) => card.status === 'known').length;
  const discarded = currentDeck.cards.length - active.length;
  const parts = [`${active.length} active`, `${known} known`];
  if (discarded) parts.push(`${discarded} discarded`);
  parts.push('Changes save automatically');
  studyElements.deckMeta.textContent = parts.join(' · ');
}

function renderStudyDeck() {
  if (!currentDeck) return;
  practiceSession = null;
  studyElements.createView.hidden = true;
  studyElements.deckView.hidden = false;
  studyElements.list.hidden = false;
  studyElements.practice.hidden = true;
  studyElements.deckTitle.textContent = currentDeck.topic;
  updateDeckMeta();
  if (!currentDeck.cards.length) {
    studyElements.list.replaceChildren(studyNode('p', 'faq-muted', 'This deck has no cards. Create another deck from your documents.'));
    return;
  }
  studyElements.list.replaceChildren(...currentDeck.cards.map((card, index) => {
    const article = studyNode('article', 'study-card');
    article.dataset.status = card.status || 'kept';
    const topline = studyNode('div', 'study-card-topline');
    const state = studyNode('span', 'study-card-state', cardStatusLabel(card.status));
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
    const answerLabel = studyNode('label', 'study-card-answer-label', 'Answer');
    const answer = document.createElement('textarea');
    answer.rows = 3;
    answer.maxLength = 10000;
    answer.value = card.answer;
    answer.setAttribute('aria-label', `Answer for card ${index + 1}`);
    answer.addEventListener('change', () => saveCard(card, article, question, answer));
    answerLabel.append(answer);
    answerArea.append(answerLabel);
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
    const remove = studyNode('button', 'button button-outline study-card-delete', 'Delete');
    remove.type = 'button';
    remove.addEventListener('click', () => deleteCard(card, article));
    const saveState = studyNode('span', 'study-card-save-state', 'Saved');
    saveState.dataset.state = 'saved';
    actions.append(reveal, keep, discard, remove, saveState);

    article.append(topline, questionLabel, answerArea, actions);
    return article;
  }));
}

async function persistCard(card, updates) {
  const deckId = currentDeck?.id;
  if (!deckId) throw new Error('Open a saved deck before editing cards.');
  const previous = cardSaveQueues.get(card.id) || Promise.resolve();
  const pending = previous.catch(() => {}).then(async () => {
    const body = {
      question: updates.question ?? card.question,
      answer: updates.answer ?? card.answer,
      status: updates.status ?? card.status ?? 'kept',
    };
    const deck = await studyRequest(
      `/api/study-cards/${encodeURIComponent(deckId)}/cards/${encodeURIComponent(card.id)}?collection=${encodeURIComponent(studyCollection)}`,
      { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
    );
    if (currentDeck?.id === deckId) currentDeck = deck;
    Object.assign(card, body);
    return deck;
  });
  cardSaveQueues.set(card.id, pending);
  return pending;
}

async function saveCard(card, article, question, answer, status = article.dataset.status) {
  const saveState = article.querySelector('.study-card-save-state');
  showStudyFeedback(studyElements.deckFeedback, '');
  saveState.textContent = 'Saving…';
  saveState.dataset.state = 'saving';
  article.dataset.status = status;
  article.querySelector('.study-card-state').textContent = cardStatusLabel(status);
  article.querySelectorAll('.study-card-actions .button').forEach((button) => {
    if (button.textContent === 'Keep') button.classList.toggle('is-selected', status === 'kept');
    if (button.textContent === 'Discard') button.classList.toggle('is-selected', status === 'discarded');
  });
  try {
    await persistCard(card, { question: question.value, answer: answer.value, status });
    saveState.textContent = 'Saved';
    saveState.dataset.state = 'saved';
    updateDeckMeta();
  } catch (error) {
    saveState.textContent = 'Retry save';
    saveState.dataset.state = 'error';
    showStudyFeedback(studyElements.deckFeedback, error.message, 'error');
  }
}

async function deleteCard(card, article) {
  const deckId = currentDeck?.id;
  if (!deckId) return;
  const remove = article.querySelector('.study-card-delete');
  remove.disabled = true;
  showStudyFeedback(studyElements.deckFeedback, '');
  try {
    await (cardSaveQueues.get(card.id) || Promise.resolve());
    currentDeck = await studyRequest(
      `/api/study-cards/${encodeURIComponent(deckId)}/cards/${encodeURIComponent(card.id)}?collection=${encodeURIComponent(studyCollection)}`,
      { method: 'DELETE' },
    );
    renderStudyDeck();
  } catch (error) {
    remove.disabled = false;
    showStudyFeedback(studyElements.deckFeedback, error.message, 'error');
  }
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
  practiceSession = null;
  studyElements.deckView.hidden = true;
  studyElements.createView.hidden = false;
  refreshStudyDecks();
}

function startPractice() {
  const cards = currentDeck?.cards.filter((card) => card.status !== 'discarded') || [];
  if (!cards.length) {
    showStudyFeedback(studyElements.deckFeedback, 'This deck has no active cards to practice.', 'error');
    return;
  }
  practiceSession = {
    deckId: currentDeck.id,
    cardIds: cards.map((card) => card.id),
    index: 0,
    reviewed: 0,
    known: 0,
    again: 0,
  };
  renderPractice();
}

function renderPractice() {
  if (!practiceSession || !currentDeck) return;
  const session = practiceSession;
  studyElements.list.hidden = true;
  studyElements.practice.hidden = false;
  studyElements.practiceTitle.textContent = currentDeck.topic;
  studyElements.progressBar.max = session.cardIds.length;
  studyElements.progressBar.value = session.index;
  studyElements.practiceComplete.hidden = session.index < session.cardIds.length;
  studyElements.practiceCard.hidden = session.index >= session.cardIds.length;
  if (session.index >= session.cardIds.length) {
    studyElements.practiceProgress.textContent = `${session.reviewed} of ${session.cardIds.length} cards reviewed`;
    studyElements.practiceSummary.textContent = `${session.known} known · ${session.again} to review again`;
    return;
  }

  const card = currentDeck.cards.find((candidate) => candidate.id === session.cardIds[session.index]);
  if (!card) return;
  studyElements.practiceProgress.textContent = `Card ${session.index + 1} of ${session.cardIds.length} · ${session.reviewed} marked · ${session.known} known`;
  const article = studyElements.practiceCard;
  article.replaceChildren();
  article.dataset.status = card.status || 'kept';
  article.append(
    studyNode('p', 'study-card-index', `Card ${session.index + 1}`),
    studyNode('h4', 'study-card-practice-question', card.question),
  );

  const answerArea = studyNode('section', 'study-card-practice-answer');
  answerArea.hidden = true;
  answerArea.append(studyNode('p', 'study-card-practice-answer-text', card.answer));
  if (card.sources?.length) {
    const links = studyNode('div', 'study-card-sources');
    card.sources.forEach((source) => links.append(sourceLink(source)));
    answerArea.append(links);
  }

  const reveal = studyNode('button', 'button button-outline', 'Reveal answer');
  reveal.type = 'button';
  reveal.setAttribute('aria-expanded', 'false');
  reveal.addEventListener('click', () => {
    answerArea.hidden = false;
    reveal.hidden = true;
    actions.hidden = false;
    article.classList.add('is-revealed');
    reveal.setAttribute('aria-expanded', 'true');
  });
  const actions = studyNode('div', 'study-card-practice-actions');
  actions.hidden = true;
  const again = studyNode('button', 'button button-outline', 'Again');
  again.type = 'button';
  again.addEventListener('click', () => markPracticeCard(card, 'again'));
  const known = studyNode('button', 'button button-green', 'Known');
  known.type = 'button';
  known.addEventListener('click', () => markPracticeCard(card, 'known'));
  actions.append(again, known);
  article.append(reveal, answerArea, actions);
}

async function markPracticeCard(card, status) {
  const session = practiceSession;
  if (!session || session.deckId !== currentDeck?.id) return;
  const buttons = studyElements.practiceCard.querySelectorAll('button');
  buttons.forEach((button) => { button.disabled = true; });
  showStudyFeedback(studyElements.deckFeedback, '');
  try {
    await persistCard(card, { status });
    session.reviewed += 1;
    session[status] += 1;
    session.index += 1;
    renderPractice();
    updateDeckMeta();
  } catch (error) {
    buttons.forEach((button) => { button.disabled = false; });
    showStudyFeedback(studyElements.deckFeedback, error.message, 'error');
  }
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
    studyElements.buildButton.querySelector('span').textContent = 'Create study deck';
  }
});

studyElements.refreshSources.addEventListener('click', refreshStudySources);
studyElements.refreshDecks.addEventListener('click', refreshStudyDecks);
studyElements.back.addEventListener('click', showDeckList);
studyElements.startPractice.addEventListener('click', startPractice);
studyElements.editDeck.addEventListener('click', renderStudyDeck);
studyElements.practiceAgain.addEventListener('click', startPractice);
studyElements.exportTsv.addEventListener('click', () => exportStudyDeck('tsv'));
studyElements.exportMarkdown.addEventListener('click', () => exportStudyDeck('markdown'));
window.addEventListener('studycardsview', () => {
  refreshStudySources();
  refreshStudyDecks();
});
window.addEventListener('collectionchange', (event) => {
  studyCollection = event.detail?.collection || studyElements.collection.value || 'default';
  currentDeck = null;
  practiceSession = null;
  studyElements.deckView.hidden = true;
  studyElements.createView.hidden = false;
  refreshStudySources();
  refreshStudyDecks();
});

refreshStudySources();
refreshStudyDecks();
