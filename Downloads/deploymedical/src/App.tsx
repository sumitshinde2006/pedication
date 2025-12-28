import { useState } from 'react';
import {
  FileText,
  Upload,
  Globe,
  Activity,
  ShieldAlert,
  MapPin,
  Loader2,
  AlertCircle,
  Stethoscope,
  CheckCircle,
  Building2,
} from 'lucide-react';
import { analyzeReport, analyzePdf } from './api';
import { Language, AnalyzeResponse } from './types';

function App() {
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [reportText, setReportText] = useState('');
  const [language, setLanguage] = useState<Language>('English');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [results, setResults] = useState<AnalyzeResponse | null>(null);
  

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (file.type !== 'application/pdf') {
      setError('Please upload a PDF file');
      return;
    }
    // Upload the PDF directly to the backend which performs OCR/analysis.
    setPdfFile(file);
    setError(null);
    setLoading(true);
    setResults(null);

    try {
      const lat = latitude ? parseFloat(latitude) : null;
      const lon = longitude ? parseFloat(longitude) : null;
      const data = await analyzePdf(file, language, lat, lon);
      setResults(data);
      // Optionally populate the text area with backend summary for editing
      setReportText(data.summary || '');
    } catch (err) {
      console.error(err);
      setError(err instanceof Error ? err.message : 'Failed to upload and analyze PDF.');
    } finally {
      setLoading(false);
    }
  };

  // Helper to analyze a piece of text (used by the Analyze button and OCR result)
  const analyzeText = async (textToAnalyze: string) => {
    if (!textToAnalyze.trim()) {
      setError('Please provide medical report text');
      return;
    }

    setLoading(true);
    setError(null);
    setResults(null);

    try {
      const data = await analyzeReport({
        text: textToAnalyze,
        language,
        lat: latitude ? parseFloat(latitude) : null,
        lon: longitude ? parseFloat(longitude) : null,
      });
      setResults(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to analyze report. Please try again.');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  // called by the Analyze button (for pasted text)
  const handleAnalyze = async () => {
    await analyzeText(reportText);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-white to-blue-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <div className="text-center mb-16">
          <div className="flex justify-center mb-6">
            <div className="p-4 bg-blue-600 rounded-full shadow-lg">
              <Stethoscope className="w-12 h-12 text-white" />
            </div>
          </div>
          <h1 className="text-5xl font-bold text-gray-900 mb-4">
            Medical Report AI
          </h1>
          <p className="text-xl text-gray-600 max-w-2xl mx-auto mb-8">
            Understand your medical reports in simple language
          </p>
          <button
            onClick={() =>
              document.getElementById('input-section')?.scrollIntoView({ behavior: 'smooth' })
            }
            className="inline-flex items-center px-8 py-4 bg-blue-600 text-white rounded-lg font-semibold hover:bg-blue-700 transition-all transform hover:scale-105 shadow-lg"
          >
            <FileText className="w-5 h-5 mr-2" />
            Analyze Medical Report
          </button>
        </div>

        <div id="input-section" className="bg-white rounded-2xl shadow-xl p-8 mb-8">
          <h2 className="text-2xl font-bold text-gray-900 mb-6 flex items-center">
            <Upload className="w-6 h-6 mr-3 text-blue-600" />
            Upload & Analyze Report
          </h2>

          <div className="space-y-6">
            <div>
              <label className="block text-sm font-semibold text-gray-700 mb-2">
                Upload Medical Report (PDF)
              </label>
              <div className="flex items-center space-x-4">
                <input
                  type="file"
                  accept=".pdf"
                  onChange={handleFileChange}
                  className="block w-full text-sm text-gray-500 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100 file:cursor-pointer cursor-pointer"
                />
                {loading && (
                  <Loader2 className="w-5 h-5 text-blue-600 animate-spin" />
                )}
              </div>
              {pdfFile && (
                <div className="mt-2 flex items-center space-x-4">
                  <p className="text-sm text-green-600 flex items-center">
                    <CheckCircle className="w-4 h-4 mr-1" />
                    {pdfFile.name}
                  </p>
                  <div className="flex items-center space-x-2">
                    <span className="text-sm text-gray-600">Uploaded and sent to backend</span>
                  </div>
                </div>
              )}
              
            </div>

            <div>
              <label className="block text-sm font-semibold text-gray-700 mb-2">
                Medical Report Text
              </label>
              <textarea
                value={reportText}
                onChange={(e) => setReportText(e.target.value)}
                placeholder="Text will be extracted from PDF or paste your medical report here..."
                rows={8}
                className="w-full px-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
              />
            </div>

            <div className="grid grid-cols-1 gap-6">
              <div>
                <label className="block text-sm font-semibold text-gray-700 mb-2">
                  <Globe className="w-4 h-4 inline mr-1" />
                  Language
                </label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as Language)}
                  className="w-full px-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                >
                  <option value="English">English</option>
                  <option value="Hindi">Hindi</option>
                  <option value="Marathi">Marathi</option>
                  <option value="Tamil">Tamil</option>
                  <option value="Telugu">Telugu</option>
                  <option value="Kannada">Kannada</option>
                  <option value="Malayalam">Malayalam</option>
                  <option value="Gujarati">Gujarati</option>
                  <option value="Punjabi">Punjabi</option>
                  <option value="Bengali">Bengali</option>
                  <option value="Odia">Odia</option>
                  <option value="Assamese">Assamese</option>
                </select>
              </div>
            </div>

            {error && (
              <div className="flex items-center p-4 bg-red-50 border border-red-200 rounded-lg">
                <AlertCircle className="w-5 h-5 text-red-600 mr-3" />
                <p className="text-red-700">{error}</p>
              </div>
            )}

            <button
              onClick={handleAnalyze}
              disabled={loading || !reportText.trim()}
              className="w-full flex items-center justify-center px-6 py-4 bg-blue-600 text-white rounded-lg font-semibold hover:bg-blue-700 transition-all disabled:bg-gray-400 disabled:cursor-not-allowed shadow-lg"
            >
              {loading ? (
                <>
                  <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                  Analyzing Report...
                </>
              ) : (
                <>
                  <Activity className="w-5 h-5 mr-2" />
                  Analyze Report
                </>
              )}
            </button>
          </div>
        </div>

        {results && (
          <div className="space-y-6">
            <div className="bg-white rounded-2xl shadow-xl p-8">
              <h3 className="text-2xl font-bold text-gray-900 mb-4 flex items-center">
                <FileText className="w-6 h-6 mr-3 text-blue-600" />
                Simplified Medical Summary
              </h3>
              <p className="text-gray-700 leading-relaxed">{results.summary}</p>
            </div>

            {results.translated && (
              <div className="bg-white rounded-2xl shadow-xl p-8">
                <h3 className="text-2xl font-bold text-gray-900 mb-4 flex items-center">
                  <Globe className="w-6 h-6 mr-3 text-blue-600" />
                  Translated Explanation
                </h3>
                <p className="text-gray-700 leading-relaxed">{results.translated}</p>
              </div>
            )}

            {results.diseases && results.diseases.length > 0 && (
              <div className="bg-white rounded-2xl shadow-xl p-8">
                <h3 className="text-2xl font-bold text-gray-900 mb-4 flex items-center">
                  <Activity className="w-6 h-6 mr-3 text-red-600" />
                  Detected Conditions
                </h3>
                <div className="flex flex-wrap gap-3">
                  {results.diseases.map((disease, index) => (
                    <span
                      key={index}
                      className="px-4 py-2 bg-red-50 text-red-700 rounded-full font-medium border border-red-200"
                    >
                      {disease}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {results.precautions && results.precautions.length > 0 && (
              <div className="bg-white rounded-2xl shadow-xl p-8">
                <h3 className="text-2xl font-bold text-gray-900 mb-4 flex items-center">
                  <ShieldAlert className="w-6 h-6 mr-3 text-green-600" />
                  Recommended Precautions
                </h3>
                <ul className="space-y-3">
                  {results.precautions.map((precaution, index) => (
                    <li key={index} className="flex items-start">
                      <CheckCircle className="w-5 h-5 text-green-600 mr-3 mt-0.5 flex-shrink-0" />
                      <span className="text-gray-700">{precaution}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {results.hospitals && results.hospitals.length > 0 && (
              <div className="bg-white rounded-2xl shadow-xl p-8">
                <h3 className="text-2xl font-bold text-gray-900 mb-4 flex items-center">
                  <Building2 className="w-6 h-6 mr-3 text-blue-600" />
                  Nearby Hospitals
                </h3>
                <div className="space-y-3">
                  {results.hospitals.map((hospital, index) => (
                    <div
                      key={index}
                      className="flex items-center justify-between p-4 bg-blue-50 rounded-lg border border-blue-200"
                    >
                      <span className="font-medium text-gray-900">{hospital.name}</span>
                      <span className="text-blue-700 font-semibold">
                        {hospital.distance_km.toFixed(2)} km
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="bg-yellow-50 border-2 border-yellow-300 rounded-2xl p-6">
              <div className="flex items-start">
                <AlertCircle className="w-6 h-6 text-yellow-700 mr-3 mt-0.5 flex-shrink-0" />
                <div>
                  <h4 className="font-bold text-yellow-900 mb-2">Medical Disclaimer</h4>
                  <p className="text-yellow-800">
                    {results.disclaimer ||
                      'This information is AI-generated and not a medical diagnosis. Consult a doctor.'}
                  </p>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      <footer className="bg-white border-t border-gray-200 mt-16 py-8">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center text-gray-600">
          <p>Medical Report AI - Helping you understand your health reports better</p>
        </div>
      </footer>
    </div>
  );
}

export default App;
