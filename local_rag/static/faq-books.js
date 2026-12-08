const faqBookElements = {
  select: document.querySelector('#faq-book-select'),
  createForm: document.querySelector('#faq-book-create-form'),
  newTitle: document.querySelector('#faq-book-new-title'),
  titleForm: document.querySelector('#faq-book-title-form'),
  titleInput: document.querySelector('#faq-book-title-input'),
  deleteBook: document.querySelector('#faq-book-delete'),
  exports: document.querySelector('#faq-book-exports'),
  exportMarkdown: document.querySelector('#faq-book-export-markdown'),
  exportHtml: document.querySelector('#faq-book-export-html'),
  feedback: document.querySelector('#faq-book-feedback'),
  items: document.querySelector('#faq-book-items'),
  dialog: document.querySelector('#faq-book-add-dialog'),
  dialogSelect: document.querySelector('#faq-book-target-select'),
  addExisting: document.querySelector('#faq-book-add-existing'),
  dialogCreateForm: document.querySelector('#faq-book-dialog-create-form'),
  dialogTitle: document.querySelector('#faq-book-dialog-title-input'),
  dialogFeedback: document.querySelector('#faq-book-dialog-feedback'),
};

let faqBookCollection = localStorage.getItem('local-rag-current-collection') || 'default';
let faqBookList = [];
let currentFaqBook = null;
let pendingFaqBookAnswer = null;

function faqBookPath(collection) {
  return `/api/faq-books?collection=${encodeURIComponent(collection)}`;
}

function activeFaqBookKey(collection = faqBookCollection) {
  return `local-rag-faq-book-${collection}`;
}

async function faqBookRequest(url, options = {}) {
  const response = await fetch(url, options);
  const payload = response.headers.get('content-type')?.includes('json')
    ? await response.json()
    : await response.text();
  if (!response.ok) {
    throw new Error(payload.detail || payload || `请求失败（${response.status}）`);
  }
  return payload;
}

function faqBookFeedback(message, kind = 'success') {
  faqBookElements.feedback.textContent = message;
  faqBookElements.feedback.dataset.kind = kind;
  faqBookElements.feedback.hidden = !message;
}

function updateActiveFaqBook(bookId) {
  if (bookId) localStorage.setItem(activeFaqBookKey(), bookId);
  else localStorage.removeItem(activeFaqBookKey());
}

async function loadFaqBook(bookId) {
  if (!bookId) {
    currentFaqBook = null;
    faqBookElements.titleForm.hidden = true;
    faqBookElements.exports.hidden = true;
    faqBookElements.items.replaceChildren();
    faqBookElements.items.append(
      node('div', 'faq-empty-state', ''),
    );
    const empty = faqBookElements.items.firstElementChild;
    empty.replaceChildren(
      node('strong', '', '还没有手册'),
      node('span', '', '新建手册，或从问答结果中加入已核对的答案。'),
    );
    return;
  }
  const book = await faqBookRequest(
    `/api/faq-books/${encodeURIComponent(bookId)}?collection=${encodeURIComponent(faqBookCollection)}`,
  );
  currentFaqBook = book;
  updateActiveFaqBook(book.id);
  faqBookElements.titleInput.value = book.title;
  faqBookElements.titleForm.hidden = false;
  faqBookElements.exports.hidden = false;
  faqBookElements.select.value = book.id;
  renderFaqBook(book);
}

async function refreshFaqBooks(preferredId = localStorage.getItem(activeFaqBookKey())) {
  const payload = await faqBookRequest(faqBookPath(faqBookCollection));
  faqBookList = payload.books;
  const options = [new Option('请选择手册', '')];
  faqBookList.forEach((book) => {
    options.push(new Option(`${book.title} · ${book.items}`, book.id));
  });
  faqBookElements.select.replaceChildren(...options);
  faqBookElements.dialogSelect.replaceChildren(...[
    new Option('请选择手册', ''),
    ...faqBookList.map((book) => new Option(book.title, book.id)),
  ]);

  const selectedId = faqBookList.some((book) => book.id === preferredId)
    ? preferredId
    : faqBookList.length === 1 ? faqBookList[0].id : '';
  updateActiveFaqBook(selectedId);
  faqBookElements.select.value = selectedId;
  if (selectedId) {
    await loadFaqBook(selectedId);
  } else {
    await loadFaqBook(null);
  }
}

function renderFaqBook(book) {
  if (!book.items.length) {
    const empty = document.createElement('div');
    empty.className = 'faq-empty-state';
    empty.append(
      node('strong', '', '手册里还没有问答'),
      node('span', '', '返回文档工作台提问，再把满意的答案加入这本手册。'),
    );
    faqBookElements.items.replaceChildren(empty);
    return;
  }

  const entries = book.items.map((item, index) => {
    const entry = node('article', 'faq-book-entry');
    entry.dataset.itemId = item.id;
    const heading = node('div', 'faq-book-entry-header');
    heading.append(node('span', '', `第 ${index + 1} 条`));
    const order = node('div', 'faq-book-entry-order');
    const moveUp = node('button', 'button button-outline', '上移');
    moveUp.type = 'button';
    moveUp.disabled = index === 0;
    moveUp.addEventListener('click', () => moveFaqBookItem(index, -1));
    const moveDown = node('button', 'button button-outline', '下移');
    moveDown.type = 'button';
    moveDown.disabled = index === book.items.length - 1;
    moveDown.addEventListener('click', () => moveFaqBookItem(index, 1));
    order.append(moveUp, moveDown);
    heading.append(order);

    const questionLabel = node('label', '', '问题');
    const question = document.createElement('textarea');
    question.name = 'question';
    question.value = item.question;
    question.rows = 2;
    questionLabel.append(question);
    const answerLabel = node('label', '', '答案');
    const answer = document.createElement('textarea');
    answer.name = 'answer';
    answer.value = item.answer;
    answer.rows = 4;
    answerLabel.append(answer);

    const sources = node('section', 'faq-book-entry-sources');
    sources.append(node('h4', '', '回答时引用的原文'));
    item.sources.forEach((source) => {
      const sourceCard = node('div', 'faq-book-source');
      const link = node('a', '', `${source.title || source.document || '未命名来源'} · ${formatLocation(source.location)}`);
      link.href = window.localRagSourceUrl(source, faqBookCollection);
      link.target = '_blank';
      link.rel = 'noreferrer';
      sourceCard.append(link);
      if (source.page) sourceCard.append(node('span', 'result-location', ` · 第 ${source.page} 页`));
      sourceCard.append(node('p', '', source.excerpt || '此引用没有保存摘录。'));
      sources.append(sourceCard);
    });
    if (!item.sources.length) sources.append(node('p', 'faq-muted', '此条目没有保存来源。'));

    const actions = node('div', 'faq-book-entry-actions');
    const save = node('button', 'button button-green', '保存修改');
    save.type = 'button';
    save.addEventListener('click', () => saveFaqBookItem(item.id, question.value, answer.value));
    const remove = node('button', 'button button-outline faq-book-delete', '删除条目');
    remove.type = 'button';
    remove.addEventListener('click', () => removeFaqBookItem(item.id));
    actions.append(save, remove);
    entry.append(heading, questionLabel, answerLabel, sources, actions);
    return entry;
  });
  faqBookElements.items.replaceChildren(...entries);
}

async function createFaqBook(title, answer = null) {
  const book = await faqBookRequest('/api/faq-books', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ collection: faqBookCollection, title }),
  });
  await refreshFaqBooks(book.id);
  if (answer) await addAnswerToFaqBook(book.id, answer);
  else faqBookFeedback(`已创建“${book.title}”。`);
}

async function addAnswerToFaqBook(bookId, answer) {
  if (!answer.sources?.length) throw new Error('此答案没有可保存的原文依据。');
  const book = await faqBookRequest(`/api/faq-books/${encodeURIComponent(bookId)}/items`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      collection: answer.collection,
      question: answer.question,
      answer: answer.answer,
      sources: answer.sources,
    }),
  });
  updateActiveFaqBook(bookId);
  if (document.querySelector('.workspace').classList.contains('show-faq-books')) {
    faqBookList = await faqBookRequest(faqBookPath(faqBookCollection)).then((payload) => payload.books);
    faqBookElements.select.replaceChildren(
      new Option('请选择手册', ''),
      ...faqBookList.map((item) => new Option(`${item.title} · ${item.items}`, item.id)),
    );
    await loadFaqBook(bookId);
  }
  faqBookFeedback(`已加入“${book.title}”。`);
}

async function handleFaqBookAdd(event) {
  const answer = event.detail;
  if (!answer.sources?.length) {
    answer.feedback.textContent = '没有可保存的原文依据。';
    answer.feedback.dataset.kind = 'error';
    return;
  }
  answer.button.disabled = true;
  answer.feedback.textContent = '正在加入手册…';
  answer.feedback.dataset.kind = 'success';
  try {
    const payload = await faqBookRequest(faqBookPath(answer.collection));
    const books = payload.books;
    faqBookList = books;
    const activeId = localStorage.getItem(activeFaqBookKey(answer.collection));
    const activeBook = books.find((book) => book.id === activeId);
    if (activeBook) {
      await addAnswerToFaqBook(activeBook.id, answer);
      answer.feedback.textContent = `已加入“${activeBook.title}”。`;
      answer.button.textContent = '已加入手册';
      return;
    }
    if (books.length === 1) {
      localStorage.setItem(activeFaqBookKey(answer.collection), books[0].id);
      await addAnswerToFaqBook(books[0].id, answer);
      answer.feedback.textContent = `已加入“${books[0].title}”。`;
      answer.button.textContent = '已加入手册';
      return;
    }
    pendingFaqBookAnswer = answer;
    faqBookElements.dialogFeedback.textContent = '';
    faqBookElements.dialogSelect.value = '';
    faqBookElements.dialogTitle.value = '';
    faqBookElements.dialog.showModal();
  } catch (error) {
    answer.button.disabled = false;
    answer.feedback.textContent = error.message;
    answer.feedback.dataset.kind = 'error';
  }
}

async function saveFaqBookItem(itemId, question, answer) {
  try {
    await faqBookRequest(`/api/faq-books/${encodeURIComponent(currentFaqBook.id)}/items/${encodeURIComponent(itemId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection: faqBookCollection, question, answer }),
    });
    await loadFaqBook(currentFaqBook.id);
    faqBookFeedback('已保存条目修改。');
  } catch (error) {
    faqBookFeedback(error.message, 'error');
  }
}

async function moveFaqBookItem(index, offset) {
  const itemIds = currentFaqBook.items.map((item) => item.id);
  const target = index + offset;
  [itemIds[index], itemIds[target]] = [itemIds[target], itemIds[index]];
  try {
    const book = await faqBookRequest(`/api/faq-books/${encodeURIComponent(currentFaqBook.id)}/order`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection: faqBookCollection, item_ids: itemIds }),
    });
    currentFaqBook = book;
    renderFaqBook(book);
    faqBookFeedback('已调整条目顺序。');
  } catch (error) {
    faqBookFeedback(error.message, 'error');
  }
}

async function removeFaqBookItem(itemId) {
  try {
    const book = await faqBookRequest(
      `/api/faq-books/${encodeURIComponent(currentFaqBook.id)}/items/${encodeURIComponent(itemId)}?collection=${encodeURIComponent(faqBookCollection)}`,
      { method: 'DELETE' },
    );
    currentFaqBook = book;
    renderFaqBook(book);
    await refreshFaqBooks(book.id);
    faqBookFeedback('已删除手册条目。');
  } catch (error) {
    faqBookFeedback(error.message, 'error');
  }
}

async function downloadFaqBookExport(format) {
  const response = await fetch(
    `/api/faq-books/${encodeURIComponent(currentFaqBook.id)}/export?collection=${encodeURIComponent(faqBookCollection)}&format=${encodeURIComponent(format)}`,
  );
  if (!response.ok) throw new Error(`导出失败（${response.status}）`);
  const blob = await response.blob();
  const disposition = response.headers.get('content-disposition') || '';
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const filename = encoded
    ? decodeURIComponent(encoded)
    : `常见问题手册.${format === 'html' ? 'html' : 'md'}`;
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

faqBookElements.select.addEventListener('change', async () => {
  const bookId = faqBookElements.select.value;
  updateActiveFaqBook(bookId);
  try {
    await loadFaqBook(bookId);
  } catch (error) {
    faqBookFeedback(error.message, 'error');
  }
});

faqBookElements.createForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  try {
    await createFaqBook(faqBookElements.newTitle.value);
    faqBookElements.createForm.reset();
  } catch (error) {
    faqBookFeedback(error.message, 'error');
  }
});

faqBookElements.titleForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  try {
    await faqBookRequest(`/api/faq-books/${encodeURIComponent(currentFaqBook.id)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection: faqBookCollection, title: faqBookElements.titleInput.value }),
    });
    await refreshFaqBooks(currentFaqBook.id);
    faqBookFeedback('已保存手册名称。');
  } catch (error) {
    faqBookFeedback(error.message, 'error');
  }
});

faqBookElements.deleteBook.addEventListener('click', async () => {
  if (!currentFaqBook || !window.confirm(`删除“${currentFaqBook.title}”及其全部条目？`)) return;
  try {
    await faqBookRequest(
      `/api/faq-books/${encodeURIComponent(currentFaqBook.id)}?collection=${encodeURIComponent(faqBookCollection)}`,
      { method: 'DELETE' },
    );
    updateActiveFaqBook(null);
    await refreshFaqBooks('');
    faqBookFeedback('已删除手册。');
  } catch (error) {
    faqBookFeedback(error.message, 'error');
  }
});

faqBookElements.exportMarkdown.addEventListener('click', () => {
  downloadFaqBookExport('markdown').catch((error) => faqBookFeedback(error.message, 'error'));
});
faqBookElements.exportHtml.addEventListener('click', () => {
  downloadFaqBookExport('html').catch((error) => faqBookFeedback(error.message, 'error'));
});

faqBookElements.addExisting.addEventListener('click', async () => {
  if (!pendingFaqBookAnswer || !faqBookElements.dialogSelect.value) {
    faqBookElements.dialogFeedback.textContent = '请选择一本手册。';
    return;
  }
  try {
    const id = faqBookElements.dialogSelect.value;
    await addAnswerToFaqBook(id, pendingFaqBookAnswer);
    pendingFaqBookAnswer.feedback.textContent = `已加入“${faqBookList.find((book) => book.id === id)?.title || '手册'}”。`;
    pendingFaqBookAnswer.button.textContent = '已加入手册';
    faqBookElements.dialog.close();
    pendingFaqBookAnswer = null;
  } catch (error) {
    faqBookElements.dialogFeedback.textContent = error.message;
  }
});

faqBookElements.dialogCreateForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!pendingFaqBookAnswer) return;
  try {
    const answer = pendingFaqBookAnswer;
    await createFaqBook(faqBookElements.dialogTitle.value, answer);
    answer.feedback.textContent = `已加入“${faqBookElements.dialogTitle.value.trim()}”。`;
    answer.button.textContent = '已加入手册';
    faqBookElements.dialogCreateForm.reset();
    faqBookElements.dialog.close();
    pendingFaqBookAnswer = null;
  } catch (error) {
    faqBookElements.dialogFeedback.textContent = error.message;
  }
});

faqBookElements.dialog.addEventListener('close', () => {
  if (pendingFaqBookAnswer) pendingFaqBookAnswer.button.disabled = false;
});

window.addEventListener('faqbookadd', handleFaqBookAdd);
window.addEventListener('faqbooksopen', () => {
  refreshFaqBooks().catch((error) => faqBookFeedback(error.message, 'error'));
});
window.addEventListener('collectionchange', (event) => {
  faqBookCollection = event.detail.collection;
  if (document.querySelector('.workspace').classList.contains('show-faq-books')) {
    refreshFaqBooks().catch((error) => faqBookFeedback(error.message, 'error'));
  }
});
