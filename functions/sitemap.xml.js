import { getSongCatalog } from './_catalog.js'

const SITE_URL = 'https://khanhmelodymussic.com'

function xmlEscape(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&apos;',
  })[character])
}

export async function onRequest({ env }) {
  let songs
  try {
    songs = await getSongCatalog(env)
  } catch (error) {
    console.error('Could not load catalog for the sitemap.', error)
    return new Response('Song sitemap is temporarily unavailable.', {
      status: 503,
      headers: {
        'Content-Type': 'text/plain; charset=utf-8',
        'Cache-Control': 'no-cache, no-store, must-revalidate',
      },
    })
  }

  const entries = [
    `<url><loc>${SITE_URL}/</loc></url>`,
    ...songs.map((song) => {
      const lastModified = Date.parse(song.updated_at || song.created_at || '')
      const lastmod = Number.isFinite(lastModified)
        ? `<lastmod>${new Date(lastModified).toISOString()}</lastmod>`
        : ''
      return `<url><loc>${SITE_URL}/song/${encodeURIComponent(song.id)}</loc>${lastmod}</url>`
    }),
  ]
  const xml = `<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${entries.join('')}</urlset>`

  return new Response(xml, {
    headers: {
      'Content-Type': 'application/xml; charset=utf-8',
      'Cache-Control': 'no-cache, no-store, must-revalidate',
      'X-Content-Type-Options': 'nosniff',
    },
  })
}
