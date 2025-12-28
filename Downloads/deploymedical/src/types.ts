export type Language = 'English' | 'Hindi' | 'Marathi' | 'Tamil' | 'Telugu' | 'Kannada' | 'Malayalam' | 'Gujarati' | 'Punjabi' | 'Bengali' | 'Odia' | 'Assamese';

export interface AnalyzeRequest {
  text: string;
  language: Language;
  lat: number | null;
  lon: number | null;
}

export interface Hospital {
  name: string;
  distance_km: number;
}

export interface AnalyzeResponse {
  summary: string;
  diseases: string[];
  precautions: string[];
  translated: string;
  hospitals: Hospital[];
  disclaimer: string;
}
