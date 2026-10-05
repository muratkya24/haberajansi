"""S8: üç model SDK'sı ve PTB anahtarsız içe aktarılıp istemci nesneleri kurulabiliyor mu?"""
import anthropic
import openai
from google import genai
from telegram.ext import ApplicationBuilder

genai.Client(api_key="yok")
openai.AsyncOpenAI(api_key="yok", base_url="http://localhost:11434/v1")
anthropic.AsyncAnthropic(api_key="yok")
app = ApplicationBuilder().token("123:ABC").base_url("http://127.0.0.1:9/bot").build()
print("tamam: genai", genai.__version__, "openai", openai.__version__, "anthropic", anthropic.__version__,
      "ptb", app.bot.base_url)
