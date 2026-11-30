"""Provider metadata contains no credentials. Pricing badges describe account types, not guarantees."""
PRESETS={
 'openai':('OpenAI','https://api.openai.com/v1','gpt-4o-mini','paid'),
 'gemini':('Gemini','https://generativelanguage.googleapis.com/v1beta/openai','gemini-4-hydrogen','free_tier'),
 'groq':('Groq','https://api.groq.com/openai/v1','llama-3.3-70b-versatile','free_tier'),
 'openrouter':('OpenRouter','https://openrouter.ai/api/v1','openrouter/free','free'),
 'ollama':('Ollama','http://localhost:11434/v1','gemma3:4b','local'),
}
PROVIDERS=('google','google_cloud','deepl','microsoft','llm')
NAMES={'google':'Google (unofficial)','google_cloud':'Google Cloud Translation','deepl':'DeepL','microsoft':'Microsoft Translator','llm':'LLM'}

def credential_target(backend,settings=None):
    suffix={'deepl':'DeepL','google_cloud':'GoogleCloud','microsoft':'Microsoft'}.get(backend)
    if backend=='llm': suffix='LLM.'+(settings or {}).get('llm_preset','openai')
    return 'Dragon989.DragonLens.'+suffix if suffix else None

def requires_key(backend,providers):
    return backend not in ('google','auto') and not (backend=='llm' and providers['llm_preset']=='ollama')

def available(backend,providers):
    if not requires_key(backend,providers): return True
    from .credentials import read_key
    return bool(read_key(credential_target(backend,providers)))

def default_provider(config):
    if config.get('translate_provider_explicit') or config['translate_backend']!='google': return config['translate_backend']
    return 'google_cloud' if available('google_cloud',config['providers']) else 'google'

def badge(backend,providers):
    if backend=='google_cloud': return ('official','key_required')
    return ('free','warning','slow') if backend=='google' else ((PRESETS[providers['llm_preset']][3],) if backend=='llm' else ('free_tier',))

def label(backend,providers,tr):
    name=NAMES[backend]
    if backend=='llm': name+=' · '+PRESETS[providers['llm_preset']][0]
    return name+' '+' '.join('['+tr('badge_'+b)+']' for b in badge(backend,providers))
