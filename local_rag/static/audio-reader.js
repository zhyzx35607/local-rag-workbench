const reader = document.querySelector('#audio-reader');
const title = document.querySelector('#audio-title');
const filename = document.querySelector('#audio-filename');
const player = document.querySelector('#audio-player');
const feedback = document.querySelector('#audio-feedback');
const search = document.querySelector('#audio-transcript-search');
const segmentList = document.querySelector('#audio-segments');

const route = new URL(window.location.href);
const passageId = route.pathname.split('/').filter(Boolean).at(-1);
const collection = route.searchParams.get('collection') || 'default';
let segments = [];
let selectedSegment = null;
let seekOnLoad = null;

function audioNode(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function timeLabel(seconds) {
  const value = Math.max(0, Number(seconds) || 0);
  const hours = Math.floor(value / 3600);
  const minutes = Math.floor((value % 3600) / 60);
  const wholeSeconds = Math.floor(value % 60);
  const fraction = Math.floor((value % 1) * 1000);
  const prefix = hours ? `${String(hours).padStart(2, '0')}:` : '';
  return `${prefix}${String(minutes).padStart(2, '0')}:${String(wholeSeconds).padStart(2, '0')}.${String(fraction).padStart(3, '0')}`;
}

function updateSelected(segment) {
  selectedSegment = segment;
  segmentList.querySelectorAll('.audio-segment').forEach((item) => {
    const active = Number(item.dataset.segmentId) === segment?.id;
    item.classList.toggle('is-active', active);
    if (active) item.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  });
}

function seekTo(segment, play = true) {
  if (!segment) return;
  const target = Number(segment.start_seconds);
  if (!Number.isFinite(target)) return;
  updateSelected(segment);
  player.currentTime = target;
  route.searchParams.set('t', String(target));
  route.hash = `segment-${segment.id}`;
  window.history.replaceState(null, '', route);
  feedback.textContent = `Ready at ${timeLabel(target)}. ${segment.text}`;
  if (play) player.play().catch(() => {
    feedback.textContent = `Ready at ${timeLabel(target)}. Press play to hear this passage.`;
  });
}

function renderSegments() {
  const query = search.value.trim().toLocaleLowerCase();
  const visible = segments.filter((segment) => !query || segment.text.toLocaleLowerCase().includes(query));
  if (!visible.length) {
    segmentList.replaceChildren(audioNode('p', 'audio-empty', query ? 'No transcript passages match that search.' : 'This recording has no transcript passages yet.'));
    return;
  }
  const cards = visible.map((segment) => {
    const card = audioNode('article', 'audio-segment');
    card.dataset.segmentId = String(segment.id);
    const button = audioNode('button', 'audio-segment-time', timeLabel(segment.start_seconds));
    button.type = 'button';
    button.setAttribute('aria-label', `Play passage starting at ${timeLabel(segment.start_seconds)}`);
    button.addEventListener('click', () => seekTo(segment));
    card.append(button, audioNode('p', 'audio-segment-text', segment.text));
    return card;
  });
  segmentList.replaceChildren(...cards);
  updateSelected(selectedSegment);
}

async function loadRecording() {
  try {
    const query = new URLSearchParams({ collection });
    if (route.searchParams.has('t')) query.set('t', route.searchParams.get('t'));
    const response = await fetch(`/api/audio/${encodeURIComponent(passageId)}?${query}`);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || 'Could not open this recording.');
    title.textContent = payload.title;
    filename.textContent = payload.filename;
    segments = payload.segments || [];
    player.src = payload.audio_url;
    const hashId = Number(route.hash.match(/^#segment-(\d+)$/)?.[1]);
    const selected = segments.find((segment) => segment.id === hashId)
      || segments.find((segment) => segment.id === payload.current_segment?.id)
      || segments.find((segment) => segment.id === payload.passage_id)
      || segments[0];
    seekOnLoad = Number(payload.seek_seconds ?? selected?.start_seconds ?? 0);
    if (selected) updateSelected(selected);
    renderSegments();
    player.addEventListener('loadedmetadata', () => {
      if (seekOnLoad !== null && Number.isFinite(seekOnLoad)) {
        player.currentTime = Math.min(seekOnLoad, Math.max(0, player.duration - 0.1));
      }
      const start = selected ? timeLabel(selected.start_seconds) : timeLabel(seekOnLoad || 0);
      feedback.textContent = `Recording ready at ${start}. Press play to hear the cited passage.`;
    }, { once: true });
    player.addEventListener('timeupdate', () => {
      const current = segments.find((segment) => player.currentTime >= segment.start_seconds && player.currentTime < segment.end_seconds);
      if (current && current.id !== selectedSegment?.id) updateSelected(current);
    });
  } catch (error) {
    title.textContent = 'Recording unavailable';
    feedback.textContent = error.message;
    feedback.dataset.kind = 'error';
  }
}

search.addEventListener('input', renderSegments);
loadRecording();
