export async function exportCertificatePdf(element: HTMLElement, filename: string, signal: AbortSignal) {
  const [{ default: html2canvas }, { jsPDF }] = await Promise.all([
    import('html2canvas'), import('jspdf'),
  ])
  if (signal.aborted) return
  await document.fonts.ready
  const copy = element.cloneNode(true) as HTMLElement
  Object.assign(copy.style, {
    position: 'absolute', left: '-10000px', top: '0', width: '794px',
    maxWidth: 'none', margin: '0', padding: '40px',
  })
  copy.setAttribute('aria-hidden', 'true')
  document.body.appendChild(copy)
  let canvas: HTMLCanvasElement | undefined
  try {
    const bounds = copy.getBoundingClientRect()
    const breaks = Array.from(copy.querySelectorAll<HTMLElement>('[data-export-block]'))
      .map((block) => block.getBoundingClientRect().bottom - bounds.top)
    canvas = await html2canvas(copy, {
      scale: 2, backgroundColor: '#ffffff', logging: false,
    })
    if (signal.aborted) return
    const scale = canvas.width / bounds.width
    const boundaries = breaks.map((value) => Math.ceil(value * scale)).sort((first, second) => first - second)
    boundaries.push(canvas.height)
    const documentPdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4', compress: true })
    const printableWidth = 190
    const maxPagePixels = Math.floor(canvas.width * 277 / printableWidth)
    let top = 0
    let page = 0
    while (top < canvas.height) {
      const limit = Math.min(top + maxPagePixels, canvas.height)
      const candidates = boundaries.filter((value) => value > top && value <= limit)
      const bottom = candidates.length ? candidates[candidates.length - 1]! : limit
      const segment = document.createElement('canvas')
      segment.width = canvas.width
      segment.height = bottom - top
      const context = segment.getContext('2d')
      if (!context) throw new Error('浏览器无法生成 PDF 图像。')
      context.drawImage(canvas, 0, top, canvas.width, segment.height, 0, 0, segment.width, segment.height)
      if (page > 0) documentPdf.addPage()
      documentPdf.addImage(segment.toDataURL('image/png'), 'PNG', 10, 10,
        printableWidth, segment.height * printableWidth / canvas.width)
      segment.width = 0
      segment.height = 0
      top = bottom
      page += 1
    }
    for (let index = 1; index <= page; index += 1) {
      documentPdf.setPage(index)
      documentPdf.setFontSize(9)
      documentPdf.setTextColor(100)
      documentPdf.text(`${index} / ${page}`, 105, 292, { align: 'center' })
    }
    if (!signal.aborted) await documentPdf.save(filename, { returnPromise: true })
  } finally {
    copy.remove()
    if (canvas) {
      canvas.width = 0
      canvas.height = 0
    }
  }
}
