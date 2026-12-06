(() => {
  const audioTypes = new Set(['wav', 'mp3', 'm4a', 'flac', 'ogg']);

  function audioStart(location) {
    const match = String(location || '').match(/^\s*(\d+):(\d{2}):(\d{2}(?:\.\d+)?)[–—-]/);
    if (!match) return 0;
    return Number(match[1]) * 3600 + Number(match[2]) * 60 + Number(match[3]);
  }

  window.localRagSourceUrl = (source, collection) => {
    const fileType = String(source.file_type || '').toLowerCase().replace(/^\./, '');
    if (audioTypes.has(fileType) && source.id !== undefined) {
      const params = new URLSearchParams({
        collection: collection || source.collection || 'default',
        t: String(audioStart(source.location)),
      });
      return `/audio/${encodeURIComponent(source.id)}?${params}#segment-${encodeURIComponent(source.id)}`;
    }
    if (source.url) return source.url;
    const params = new URLSearchParams({ collection: collection || source.collection || 'default' });
    return `/source/${encodeURIComponent(source.id)}?${params}`;
  };
})();
