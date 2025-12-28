import { AnalyzeRequest, AnalyzeResponse } from './types';

// Base URL for backend API. Can be configured via Vite env var VITE_API_BASE_URL.
// Falls back to the deployed Hugging Face Space backend URL used in production.
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string) || 'https://shindesumit-deploymedical.hf.space';

/**
 * Analyze plain text via backend. Uses POST /analyze-text
 */
export async function analyzeReport(data: AnalyzeRequest): Promise<AnalyzeResponse> {
  const response = await fetch(`${API_BASE_URL}/analyze-text`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(data),
  });

  if (!response.ok) {
    let body: string | null = null;
    try {
      body = await response.text();
    } catch (e) {
      // ignore
    }
    throw new Error(`API Error: ${response.status} ${response.statusText}${body ? ` - ${body}` : ''}`);
  }

  return response.json();
}

// Upload PDF directly to backend endpoint '/analyze-pdf' using multipart/form-data.
export async function analyzePdf(
  file: File,
  language: string,
  lat?: number | null,
  lon?: number | null
): Promise<AnalyzeResponse> {
  const form = new FormData();
  // Backend expects the PDF file in a form field named 'file'
  form.append('file', file, file.name);
  form.append('language', language || 'English');
  if (lat != null) form.append('lat', String(lat));
  if (lon != null) form.append('lon', String(lon));

  const response = await fetch(`${API_BASE_URL}/analyze-pdf`, {
    method: 'POST',
    body: form,
  });

  if (!response.ok) {
    let body: string | null = null;
    try {
      body = await response.text();
    } catch (e) {
      // ignore
    }
    throw new Error(`API Error: ${response.status} ${response.statusText}${body ? ` - ${body}` : ''}`);
  }

  return response.json();
}
