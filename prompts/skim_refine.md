{{ortak}}

Görev: Aşağıdaki haberlerin Türkçe başlığını ve tek cümlelik özetini, verilen metin parçasına bakarak düzelt.

Her haber için:
- id: değiştirme.
- title_tr: En çok 90 karakter.
- one_liner_tr: Ne olduğunu ve okur için neden ilginç olabileceğini söyleyen tek cümle. En çok 160 karakter.

Mevcut başlık ve özet doğru ve açıksa aynen bırak.

Çıktı biçimi: {"items": [{"id": 1, "title_tr": "...", "one_liner_tr": "..."}]}
---USER---
<icerik>
{{haberler_json}}
</icerik>
