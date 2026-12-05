/**
 * Funções de exportação do dashboard.
 *
 * exportToPng  -- captura o elemento e baixa como imagem PNG.
 * exportToPdf  -- captura o elemento e empacota em PDF A4 paisagem.
 * exportToCsv  -- redireciona para o endpoint de download do arquivo original.
 */

import html2canvas from "html2canvas";
import { jsPDF } from "jspdf";

/** Captura um elemento HTML e devolve um HTMLCanvasElement. */
async function captureElement(el: HTMLElement): Promise<HTMLCanvasElement> {
  // Lê a cor de fundo real resolvida pelo browser (funciona com dark mode e variáveis CSS).
  // Se for transparente, usa o fundo do <body> como fallback.
  let bg = getComputedStyle(el).backgroundColor;
  if (!bg || bg === "rgba(0, 0, 0, 0)" || bg === "transparent") {
    bg = getComputedStyle(document.body).backgroundColor;
  }
  if (!bg || bg === "rgba(0, 0, 0, 0)" || bg === "transparent") {
    bg = "#ffffff"; // último recurso
  }

  return html2canvas(el, {
    backgroundColor: bg,
    scale: 2,     // resolução 2x para melhor qualidade
    useCORS: true,
    logging: false,
  });
}

/** Dispara o download de um Blob com o nome de arquivo indicado. */
function triggerDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** Sanitiza o nome do dataset para usar como nome de arquivo. */
function safeFilename(name: string): string {
  return name.replace(/[^a-z0-9_\-]/gi, "_").replace(/_+/g, "_").slice(0, 80);
}

/** Exporta o elemento #widgets como PNG. */
export async function exportToPng(datasetName: string): Promise<void> {
  const el = document.getElementById("widgets");
  if (!el) throw new Error("Nenhum gráfico para exportar.");
  const canvas = await captureElement(el);
  canvas.toBlob((blob) => {
    if (blob) triggerDownload(blob, `${safeFilename(datasetName)}_dashboard.png`);
  }, "image/png");
}

/** Exporta o elemento #widgets como PDF A4 em modo paisagem. */
export async function exportToPdf(datasetName: string): Promise<void> {
  const el = document.getElementById("widgets");
  if (!el) throw new Error("Nenhum gráfico para exportar.");
  const canvas = await captureElement(el);

  // A4 paisagem em mm: 297 x 210
  const pdf = new jsPDF({ orientation: "landscape", unit: "mm", format: "a4" });
  const pageW = pdf.internal.pageSize.getWidth();
  const pageH = pdf.internal.pageSize.getHeight();

  const imgData = canvas.toDataURL("image/png");
  const ratio = canvas.width / canvas.height;
  let imgW = pageW - 20; // margem de 10 mm de cada lado
  let imgH = imgW / ratio;

  // Se a imagem for mais alta que a página, escala pela altura.
  if (imgH > pageH - 20) {
    imgH = pageH - 20;
    imgW = imgH * ratio;
  }

  const x = (pageW - imgW) / 2;
  const y = (pageH - imgH) / 2;

  pdf.setFontSize(10);
  pdf.setTextColor(100);
  pdf.text(`DataVision — ${datasetName}`, 10, 7);

  pdf.addImage(imgData, "PNG", x, y, imgW, imgH);
  pdf.save(`${safeFilename(datasetName)}_dashboard.pdf`);
}

/**
 * Exporta o arquivo original do dataset como CSV/Excel.
 * Usa o endpoint GET /datasets/{id}/download que já existe no backend.
 * Abre numa nova aba para não interromper a navegação atual.
 */
export function exportToCsv(datasetId: number): void {
  window.open(`/datasets/${datasetId}/download`, "_blank", "noopener,noreferrer");
}
