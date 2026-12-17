(() => {
  const audioTypes = new Set(['wav', 'mp3', 'm4a', 'flac', 'ogg']);

  function audioStart(location) {
    const match = String(location || '').match(/^\s*(\d+):(\d{2}):(\d{2}(?:\.\d+)?)[–—-]/);
    if (!match) return 0;
    return Number(match[1]) * 3600 + Number(match[2]) * 60 + Number(match[3]);
  }

  window.localRagSourceUrl = (source, collection) => {
    const name = collection || source.collection || 'default';
    const fileType = String(source.file_type || '').toLowerCase().replace(/^\./, '');
    if (audioTypes.has(fileType) && source.id !== undefined) {
      const params = new URLSearchParams({
        collection: name,
        t: String(audioStart(source.location)),
      });
      return `/audio/${encodeURIComponent(source.id)}?${params}#segment-${encodeURIComponent(source.id)}`;
    }
    const path = source.url || `/source/${encodeURIComponent(source.id)}`;
    if (!path.startsWith('/source/')) return path;
    const url = new URL(path, window.location.origin);
    if (!url.searchParams.has('collection')) url.searchParams.set('collection', name);
    if (/^\/source\/[^/]+\/?$/.test(url.pathname) && !url.hash) {
      url.hash = 'annotation-source-text';
    }
    return `${url.pathname}${url.search}${url.hash}`;
  };
})();
