import { PDFDocument, StandardFonts, rgb, type PDFFont, type PDFPage } from 'pdf-lib';
import type { Assessment, Profile, Tender } from './engine';

const navy = rgb(0.06, 0.1, 0.2),
  indigo = rgb(0.23, 0.23, 0.68),
  grey = rgb(0.27, 0.32, 0.4);
const width = 595,
  height = 842,
  margin = 44;

export async function report(tender: Tender, profile: Profile, result: Assessment, done: string[]) {
  const doc = await PDFDocument.create();
  const regular = await doc.embedFont(StandardFonts.Helvetica);
  const bold = await doc.embedFont(StandardFonts.HelveticaBold);
  doc.setTitle('TenderPilot | ' + tender.id);
  doc.setAuthor('TenderPilot');
  let page: PDFPage;
  let y = 0;
  function next() {
    page = doc.addPage([width, height]);
    page.drawRectangle({ x: 0, y: height - 76, width, height: 76, color: navy });
    page.drawText('TenderPilot', {
      x: margin,
      y: height - 46,
      font: bold,
      size: 20,
      color: rgb(1, 1, 1),
    });
    page.drawText('BID REVIEW     /     CLOSED ARCHIVE', {
      x: 356,
      y: height - 42,
      font: bold,
      size: 10,
      color: rgb(0.83, 0.88, 1),
    });
    page.drawLine({
      start: { x: margin, y: 49 },
      end: { x: width - margin, y: 49 },
      color: rgb(0.82, 0.84, 0.9),
    });
    page.drawText(tender.id + '    /    ' + profile.name, {
      x: margin,
      y: 31,
      font: regular,
      size: 9,
      color: grey,
    });
    page.drawText('Page ' + doc.getPageCount(), {
      x: width - 82,
      y: 31,
      font: bold,
      size: 9,
      color: grey,
    });
    y = height - 106;
  }
  function block(text: string, font: PDFFont = regular, size = 10, color = grey) {
    const lines: string[] = [];
    let current = '';
    // Standard Helvetica has no rupee glyph. Keep all values as Indian rupees.
    for (const word of text.replaceAll('₹', 'INR ').split(' ')) {
      const line = current ? current + ' ' + word : word;
      if (font.widthOfTextAtSize(line, size) > width - margin * 2 && current) {
        lines.push(current);
        current = word;
      } else current = line;
    }
    lines.push(current);
    if (y - lines.length * (size + 4) < 58) next();
    for (const line of lines) {
      page.drawText(line, { x: margin, y, font, size, color });
      y -= size + 4;
    }
    y -= 4;
  }
  next();
  block(tender.title, bold, 18, navy);
  block(tender.buyer + '    /    ' + tender.id + '    /    Published ' + tender.published);
  block(
    'Closed ' +
      tender.deadline +
      '    /    ' +
      tender.valueLabel +
      '    /    EMD ' +
      tender.emdLabel,
  );
  block(profile.name + '   /   ' + result.status, bold, 14, indigo);
  block(
    'Declared category: ' +
      profile.category +
      '     Processing fee: INR ' +
      result.fee.toLocaleString('en-IN'),
  );
  block(
    'Historical single-contract screen based on declarations. Technical scoring, documentary review and final qualification remain with the issuer. No live verification or recommendation to bid.',
  );
  for (const check of result.checks) {
    if (y < 134) next();
    block(check.title + '    /    ' + check.state + '    /    p. ' + check.page, bold, 11, navy);
    block(check.detail);
  }
  next();
  block('Preparation checklist', bold, 18, navy);
  block(
    done.length +
      ' of ' +
      result.checklist.length +
      ' marked ready. Check marks record preparation only.',
  );
  for (const item of result.checklist) {
    block(
      (done.includes(item.text) ? '[x]    ' : '[  ]    ') +
        item.text +
        (item.page ? '    /    p. ' + item.page : '    /    Issuer schedule'),
      regular,
      11,
      navy,
    );
  }
  block('Missing or unverified', bold, 13, indigo);
  block(result.missing.join('  /  ') || 'No gaps reported. Check all original documents.');
  block('Schedule and source documents', bold, 13, indigo);
  block(tender.amendment);
  block('Page references start at the cover. Refer to the original notice and issuer schedule.');
  block(tender.source, regular, 8, indigo);
  block(tender.datesSource, regular, 8, indigo);
  return new Blob([new Uint8Array(await doc.save())], { type: 'application/pdf' });
}
