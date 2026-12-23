const DEFAULT_STREAM_PUBLIC_URL = 'https://pub-914b2d328ae64b248b1057dc9e8aad33.r2.dev'

export function streamPublicUrl(env) {
  return (env.STREAM_PUBLIC_URL || DEFAULT_STREAM_PUBLIC_URL).replace(/\/+$/, '')
}

export async function getSongCatalog(env) {
  const catalogUrl = env.STREAM_CATALOG_URL
    || `${streamPublicUrl(env)}/catalog/songs.json`
  const response = await fetch(catalogUrl, {
    cache: 'no-store',
    headers: {
      Accept: 'application/json',
      'Cache-Control': 'no-cache',
    },
  })
  if (!response.ok) {
    throw new Error(`Song catalog request failed with HTTP ${response.status}`)
  }

  const songs = await response.json()
  if (!Array.isArray(songs) || songs.some((song) => !song || !/^\d+$/.test(String(song.id)))) {
    throw new Error('Song catalog has an invalid format')
  }
  return songs
}

export function escapeHtml(value = '') {
  return String(value).replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character])
}

export function songDescription(song) {
  const title = String(song.title || 'Bài hát')
  const artist = String(song.artist || '')
  const detail = artist ? `${title} của ${artist}` : title
  const description = `Nghe ${detail} trên KhanhMelody. Khám phá bài hát và nghe nhạc trực tuyến trên điện thoại hoặc máy tính.`
  return description.length > 160 ? `${description.slice(0, 157).trimEnd()}...` : description
}

export function htmlResponse(body, status = 200) {
  return new Response(body, {
    status,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-cache, no-store, must-revalidate',
      'X-Content-Type-Options': 'nosniff',
    },
  })
}
