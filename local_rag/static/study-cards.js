const studyElements = {
  collection: document.querySelector('#collection-select'),
  panel: document.querySelector('#study-cards-view'),
  createView: document.querySelector('#study-card-create-view'),
  deckView: document.querySelector('#study-card-deck-view'),
  topic: document.querySelector('#study-card-topic'),
  count: document.querySelector('#study-card-count'),
  form: document.querySelector('#study-card-form'),
  passagePicker: document.querySelector('#study-card-passage-picker'),
  passageList: document.querySelector('#study-card-passage-list'),
  useDocuments: document.querySelector('#study-card-use-documents'),
  documentPicker: document.querySelector('#study-card-document-picker'),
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
  filter: document.querySelector('#study-card-filter'),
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
let studySourceMode = 'documents';
let selectedPassages = [];
let selectedPassageSources = [];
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
  if (!response.ok) throw new Error(payload.detail || payload.error || `请求失败（${response.status}）`);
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

function filteredStudyCards() {
  if (!currentDeck) return [];
  return currentDeck.cards
    .map((card, index) => ({ card, index }))
    .filter(({ card }) => studyElements.filter.value !== 'review'
      || (card.status !== 'known' && card.status !== 'discarded'));
}

function practiceCards() {
  const active = currentDeck?.cards.filter((card) => card.status !== 'discarded') || [];
  return studyElements.filter.value === 'review'
    ? active.filter((card) => card.status !== 'known')
    : active;
}

function updatePracticeButton() {
  studyElements.startPractice.textContent = studyElements.filter.value === 'review' ? '练习待复习卡片' : '练习卡组';
}

function renderStudySources() {
  if (!studyDocuments.length) {
    studyElements.sources.replaceChildren(studyNode('p', 'faq-muted', '此资料集中还没有已索引的文档。'));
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
  studyElements.sources.replaceChildren(studyNode('p', 'faq-muted', '正在加载文档…'));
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
  link.href = window.localRagSourceUrl(source, studyCollection);
  link.target = '_blank';
  link.rel = 'noreferrer';
  link.append(
    studyNode('strong', '', source.title || source.document || '来源文档'),
    studyNode('span', '', source.location || '原文片段'),
    studyNode('span', '', source.excerpt || '打开支持此答案的原文片段。'),
  );
  return link;
}

function cardStatusLabel(status) {
  if (status === 'discarded') return '已舍弃';
  if (status === 'known') return '已掌握';
  if (status === 'again') return '需要复习';
  return '已保留';
}

function updateDeckMeta() {
  if (!currentDeck) return;
  const active = currentDeck.cards.filter((card) => card.status !== 'discarded');
  const known = active.filter((card) => card.status === 'known').length;
  const discarded = currentDeck.cards.length - active.length;
  const parts = [`${active.length} 张有效卡片`, `${known} 张已掌握`];
  if (discarded) parts.push(`${discarded} 张已舍弃`);
  parts.push('更改会自动保存');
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
  updatePracticeButton();
  updateDeckMeta();
  const cards = filteredStudyCards();
  if (!cards.length) {
    studyElements.list.replaceChildren(studyNode('p', 'faq-muted', currentDeck.cards.length
      ? '当前筛选下没有待复习卡片。'
      : '此卡组没有卡片。请根据来源创建另一个卡组。'));
    return;
  }
  studyElements.list.replaceChildren(...cards.map(({ card, index }) => {
    const article = studyNode('article', 'study-card');
    article.dataset.status = card.status || 'kept';
    const topline = studyNode('div', 'study-card-topline');
    const state = studyNode('span', 'study-card-state', cardStatusLabel(card.status));
    topline.append(studyNode('span', 'study-card-index', `卡片 ${index + 1}`), state);

    const questionLabel = studyNode('label', 'study-card-question', '问题');
    const question = document.createElement('input');
    question.type = 'text';
    question.maxLength = 2000;
    question.value = card.question;
    question.setAttribute('aria-label', `卡片 ${index + 1} 的问题`);
    question.addEventListener('change', () => saveCard(card, article, question, answer));
    questionLabel.append(question);

    const answerArea = studyNode('section', 'study-card-answer');
    answerArea.hidden = true;
    const answerLabel = studyNode('label', 'study-card-answer-label', '答案');
    const answer = document.createElement('textarea');
    answer.rows = 3;
    answer.maxLength = 10000;
    answer.value = card.answer;
    answer.setAttribute('aria-label', `卡片 ${index + 1} 的答案`);
    answer.addEventListener('change', () => saveCard(card, article, question, answer));
    answerLabel.append(answer);
    answerArea.append(answerLabel);
    if (card.sources?.length) {
      const links = studyNode('div', 'study-card-sources');
      card.sources.forEach((source) => links.append(sourceLink(source)));
      answerArea.append(links);
    }

    const actions = studyNode('div', 'study-card-actions');
    const reveal = studyNode('button', 'button button-outline', '显示答案');
    reveal.type = 'button';
    reveal.setAttribute('aria-expanded', 'false');
    reveal.addEventListener('click', () => {
      answerArea.hidden = !answerArea.hidden;
      reveal.textContent = answerArea.hidden ? '显示答案' : '隐藏答案';
      reveal.setAttribute('aria-expanded', String(!answerArea.hidden));
    });
    const keep = studyNode('button', 'button button-outline', '保留');
    keep.type = 'button';
    keep.classList.toggle('is-selected', article.dataset.status === 'kept');
    keep.addEventListener('click', () => saveCard(card, article, question, answer, 'kept'));
    const discard = studyNode('button', 'button button-outline', '舍弃');
    discard.type = 'button';
    discard.classList.toggle('is-selected', article.dataset.status === 'discarded');
    discard.addEventListener('click', () => saveCard(card, article, question, answer, 'discarded'));
    const remove = studyNode('button', 'button button-outline study-card-delete', '删除');
    remove.type = 'button';
    remove.addEventListener('click', () => deleteCard(card, article));
    const saveState = studyNode('span', 'study-card-save-state', '已保存');
    saveState.dataset.state = 'saved';
    actions.append(reveal, keep, discard, remove, saveState);

    article.append(topline, questionLabel, answerArea, actions);
    return article;
  }));
}

async function persistCard(card, updates) {
  const deckId = currentDeck?.id;
  if (!deckId) throw new Error('请先打开已保存的卡组，再编辑卡片。');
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
  saveState.textContent = '正在保存…';
  saveState.dataset.state = 'saving';
  article.dataset.status = status;
  article.querySelector('.study-card-state').textContent = cardStatusLabel(status);
  article.querySelectorAll('.study-card-actions .button').forEach((button) => {
    if (button.textContent === '保留') button.classList.toggle('is-selected', status === 'kept');
    if (button.textContent === '舍弃') button.classList.toggle('is-selected', status === 'discarded');
  });
  try {
    await persistCard(card, { question: question.value, answer: answer.value, status });
    saveState.textContent = '已保存';
    saveState.dataset.state = 'saved';
    updateDeckMeta();
  } catch (error) {
    saveState.textContent = '重试保存';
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
  studyElements.decks.replaceChildren(studyNode('p', 'faq-muted', '正在加载已保存的卡组…'));
  try {
    const payload = await studyRequest(`/api/study-cards?collection=${encodeURIComponent(studyCollection)}`);
    const decks = payload.decks || [];
    if (!decks.length) {
      studyElements.decks.replaceChildren(studyNode('p', 'faq-muted', '还没有已保存的卡组。请根据上方所选文档生成卡组。'));
      return;
    }
    studyElements.decks.replaceChildren(...decks.map((deck) => {
      const row = studyNode('div', 'study-deck-row');
      const open = studyNode('button', 'study-deck-open');
      open.type = 'button';
      open.append(studyNode('strong', '', deck.topic), studyNode('span', '', `更新于 ${deck.updated_at}`));
      open.addEventListener('click', () => loadDeck(deck.id));
      row.append(open, studyNode('span', 'study-deck-count', `${deck.cards} 张卡片`));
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
  const cards = practiceCards();
  if (!cards.length) {
    showStudyFeedback(studyElements.deckFeedback, studyElements.filter.value === 'review'
      ? '没有待复习的卡片。'
      : '此卡组没有可用于练习的有效卡片。', 'error');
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
    studyElements.practiceProgress.textContent = `已复习 ${session.reviewed}/${session.cardIds.length} 张卡片`;
    studyElements.practiceSummary.textContent = `${session.known} 张已掌握 · ${session.again} 张需要再次复习`;
    return;
  }

  const card = currentDeck.cards.find((candidate) => candidate.id === session.cardIds[session.index]);
  if (!card) return;
  studyElements.practiceProgress.textContent = `第 ${session.index + 1}/${session.cardIds.length} 张 · 已标记 ${session.reviewed} 张 · 已掌握 ${session.known} 张`;
  const article = studyElements.practiceCard;
  article.replaceChildren();
  article.dataset.status = card.status || 'kept';
  article.append(
    studyNode('p', 'study-card-index', `卡片 ${session.index + 1}`),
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

  const reveal = studyNode('button', 'button button-outline', '显示答案');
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
  const again = studyNode('button', 'button button-outline', '需要复习');
  again.type = 'button';
  again.addEventListener('click', () => markPracticeCard(card, 'again'));
  const known = studyNode('button', 'button button-green', '已掌握');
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
    showStudyFeedback(studyElements.deckFeedback, `已下载 ${format === 'tsv' ? 'Anki TSV' : 'Markdown'}。`);
  } catch (error) {
    showStudyFeedback(studyElements.deckFeedback, error.message, 'error');
  }
}

studyElements.form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const passages = studySourceMode === 'passages' ? selectedPassages : [];
  const documents = studySourceMode === 'documents' ? chosenDocuments() : [];
  if (!passages.length && !documents.length) {
    showStudyFeedback(studyElements.feedback, studySourceMode === 'passages'
      ? '请选择至少一条有效引用。'
      : '请至少选择一份来源文档。', 'error');
    return;
  }
  studyElements.buildButton.disabled = true;
  studyElements.buildButton.querySelector('span').textContent = '正在生成…';
  showStudyFeedback(studyElements.feedback, '正在查找原文片段并生成带来源链接的卡片…');
  try {
    const deck = await studyRequest('/api/study-cards', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        collection: studyCollection,
        topic: studyElements.topic.value,
        ...(passages.length ? { passages } : { documents }),
        count: Number(studyElements.count.value),
      }),
    });
    currentDeck = deck;
    showStudyFeedback(studyElements.feedback, `已保存卡组，包含 ${deck.cards.length} 张卡片。`);
    renderStudyDeck();
  } catch (error) {
    showStudyFeedback(studyElements.feedback, error.message, 'error');
  } finally {
    studyElements.buildButton.disabled = false;
    studyElements.buildButton.querySelector('span').textContent = '创建卡组';
  }
});

studyElements.refreshSources.addEventListener('click', refreshStudySources);
studyElements.refreshDecks.addEventListener('click', refreshStudyDecks);
studyElements.back.addEventListener('click', showDeckList);
studyElements.startPractice.addEventListener('click', startPractice);
studyElements.filter.addEventListener('change', () => {
  updatePracticeButton();
  if (currentDeck && !studyElements.list.hidden) renderStudyDeck();
});
studyElements.editDeck.addEventListener('click', renderStudyDeck);
studyElements.practiceAgain.addEventListener('click', startPractice);
studyElements.exportTsv.addEventListener('click', () => exportStudyDeck('tsv'));
studyElements.exportMarkdown.addEventListener('click', () => exportStudyDeck('markdown'));
window.addEventListener('studycardsview', () => {
  refreshStudySources();
  refreshStudyDecks();
});
window.addEventListener('studycardsources', (event) => {
  const detail = event.detail || {};
  const passages = [...new Set((detail.passages || []).map(Number).filter((id) => Number.isInteger(id) && id > 0))];
  if (!passages.length) return;
  studyCollection = detail.collection || studyElements.collection.value || 'default';
  selectedPassages = passages;
  selectedPassageSources = Array.isArray(detail.sources) ? detail.sources : [];
  studySourceMode = 'passages';
  if (detail.topic) studyElements.topic.value = detail.topic;
  studyElements.passageList.replaceChildren(...passages.map((id) => {
    const source = selectedPassageSources.find((item) => Number(item.id) === id)
      || { id, title: '所选引用', location: '原文片段', excerpt: '打开此引用查看原文。' };
    return sourceLink(source);
  }));
  studyElements.documentPicker.hidden = true;
  studyElements.passagePicker.hidden = false;
  showStudyFeedback(studyElements.feedback, `已选择 ${passages.length} 条引用片段，可设置主题和卡片数量后创建卡组。`);
});
studyElements.useDocuments.addEventListener('click', () => {
  studySourceMode = 'documents';
  selectedPassages = [];
  selectedPassageSources = [];
  studyElements.passageList.replaceChildren();
  studyElements.passagePicker.hidden = true;
  studyElements.documentPicker.hidden = false;
  showStudyFeedback(studyElements.feedback, '已切换为按文档选择来源。');
});
window.addEventListener('collectionchange', (event) => {
  studyCollection = event.detail?.collection || studyElements.collection.value || 'default';
  currentDeck = null;
  practiceSession = null;
  studySourceMode = 'documents';
  selectedPassages = [];
  selectedPassageSources = [];
  studyElements.passagePicker.hidden = true;
  studyElements.documentPicker.hidden = false;
  studyElements.deckView.hidden = true;
  studyElements.createView.hidden = false;
  refreshStudySources();
  refreshStudyDecks();
});

refreshStudySources();
refreshStudyDecks();
