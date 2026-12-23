import { escapeHtml, getSongCatalog, htmlResponse, songDescription } from '../_catalog.js'

const SITE_URL = 'https://khanhmelodymussic.com'

function songPage(song) {
  const id = encodeURIComponent(song.id)
  const canonicalUrl = `${SITE_URL}/song/${id}`
  const title = `${song.title || 'Bài hát'} — ${song.artist || 'KhanhMelody'} | KhanhMelody`
  const description = songDescription(song)
  const imageUrl = `${SITE_URL}/social-preview.png`
  const schema = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'MusicRecording',
    name: song.title || 'Bài hát',
    url: canonicalUrl,
    image: imageUrl,
    description,
    inLanguage: 'vi',
  }).replace(/</g, '\\u003c')
  const album = song.album
    ? `<p><strong>Album:</strong> ${escapeHtml(song.album)}</p>`
    : ''

  return `<!doctype html>
<html lang="vi">
  <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="robots" content="index, follow, max-image-preview:large">
    <meta name="description" content="${escapeHtml(description)}">
    <link rel="canonical" href="${canonicalUrl}">
    <meta property="og:type" content="music.song">
    <meta property="og:locale" content="vi_VN">
    <meta property="og:site_name" content="KhanhMelody">
    <meta property="og:title" content="${escapeHtml(title)}">
    <meta property="og:description" content="${escapeHtml(description)}">
    <meta property="og:url" content="${canonicalUrl}">
    <meta property="og:image" content="${imageUrl}">
    <meta property="og:image:secure_url" content="${imageUrl}">
    <meta property="og:image:type" content="image/png">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:image:alt" content="Logo KhanhMelody đầy đủ — ${escapeHtml(song.title || 'bài hát')}">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="${escapeHtml(title)}">
    <meta name="twitter:description" content="${escapeHtml(description)}">
    <meta name="twitter:image" content="${imageUrl}">
    <meta name="twitter:image:alt" content="Logo KhanhMelody đầy đủ — ${escapeHtml(song.title || 'bài hát')}">
    <title>${escapeHtml(title)}</title>
    <script type="application/ld+json">${schema}</script>
    <style>
      *{box-sizing:border-box}body{margin:0;min-height:100vh;background:#101118;color:#f8f8fc;font:16px/1.7 system-ui,sans-serif}
      main{width:min(760px,100% - 32px);margin:0 auto;padding:48px 0}
      a{color:#f5a1bc}header{margin-bottom:52px;font-weight:800;font-size:22px}
      .eyebrow{color:#a995ff;letter-spacing:.16em;font-size:12px;font-weight:700}
      h1{font-size:clamp(34px,7vw,56px);line-height:1.15;margin:12px 0}
      .artist{font-size:20px;color:#c5c4d0}.details{margin:30px 0;color:#c5c4d0}
      .button{display:inline-block;padding:12px 18px;border-radius:10px;background:linear-gradient(110deg,#f1a0bd,#ad96ff);color:#17131e;text-decoration:none;font-weight:700}
      footer{margin-top:64px;border-top:1px solid #ffffff20;padding-top:20px;color:#a3a4b2;font-size:13px}
    </style>
  </head>
  <body>
    <main>
      <header><a href="${SITE_URL}/">KhanhMelody</a></header>
      <article>
        <p class="eyebrow">CHI TIẾT BÀI HÁT</p>
        <h1>${escapeHtml(song.title || 'Bài hát')}</h1>
        <p class="artist">${escapeHtml(song.artist || 'Nghệ sĩ')}</p>
        <div class="details">${album}<p>Nghe bài hát trực tuyến trên KhanhMelody. Mở danh sách nhạc để phát bài hát trên thiết bị của bạn.</p></div>
        <a class="button" href="${SITE_URL}/?song=${id}&amp;autoplay=1#catalog">Nghe bài hát</a>
        <p><a href="${SITE_URL}/">Khám phá thêm bài hát trên KhanhMelody</a></p>
      </article>
      <footer>KhanhMelody — nghe nhạc trực tuyến và khám phá bài hát.</footer>
    </main>
    <script>
      const params = new URLSearchParams(window.location.search)
      const isCrawler = /bot|crawler|spider|preview|facebookexternalhit|twitterbot/i.test(navigator.userAgent)
      if (params.get('autoplay') === '1' && !isCrawler) {
        const target = new URL('/', window.location.origin)
        target.searchParams.set('song', '${id}')
        target.searchParams.set('autoplay', '1')
        target.hash = 'catalog'
        window.location.replace(target.href)
      }
    </script>
  </body>
</html>`
}

export async function onRequest({ params, env }) {
  const id = String(params.id || '')
  if (!/^\d+$/.test(id)) {
    return htmlResponse('<!doctype html><html lang="vi"><meta charset="utf-8"><title>Không tìm thấy bài hát</title><h1>Không tìm thấy bài hát</h1><p><a href="/">Về KhanhMelody</a></p></html>', 404)
  }

  let songs
  try {
    songs = await getSongCatalog(env)
  } catch (error) {
    console.error('Could not load catalog for song detail page.', error)
    return htmlResponse('<!doctype html><html lang="vi"><meta charset="utf-8"><title>Tạm thời không thể tải bài hát</title><h1>Tạm thời không thể tải bài hát</h1><p>Vui lòng thử lại sau.</p></html>', 503)
  }

  const song = songs.find((item) => String(item.id) === id)
  if (!song) {
    return htmlResponse('<!doctype html><html lang="vi"><meta charset="utf-8"><title>Không tìm thấy bài hát</title><h1>Không tìm thấy bài hát</h1><p><a href="/">Về KhanhMelody</a></p></html>', 404)
  }

  return htmlResponse(songPage(song))
}
