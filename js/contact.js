// Sovera, versie 3: contactformulier, WhatsApp-knop en e-mailadres uit config.js
(function () {
  const cfg = window.SOVERA || {};

  // WhatsApp-knoppen en e-mailadressen alleen tonen als ze zijn ingevuld
  document.querySelectorAll('[data-wa]').forEach((el) => {
    if (!cfg.whatsapp) { el.hidden = true; return; }
    el.href = 'https://wa.me/' + cfg.whatsapp + '?text=' + encodeURIComponent(el.getAttribute('data-wa'));
    el.hidden = false;
  });
  document.querySelectorAll('[data-email]').forEach((el) => {
    if (!cfg.email) { el.hidden = true; return; }
    el.textContent = cfg.email;
    el.hidden = false;
  });

  const form = document.getElementById('contact-form');
  if (!form) return;
  const status = document.getElementById('c-status');
  const button = form.querySelector('button[type="submit"]');

  // Nog geen formulieradres: meteen laten zien, niet pas nadat iemand alles heeft ingevuld
  if (!cfg.formEndpoint) {
    const note = document.createElement('p');
    note.className = 'form__privacy';
    const tag = document.createElement('span');
    tag.className = 'todo';
    tag.textContent = 'Dit formulier werkt nog niet: de site is nog in opbouw.';
    note.appendChild(tag);
    form.prepend(note);
  }

  function setStatus(text, kind) {
    status.textContent = text;
    status.className = 'form__status ' + (kind || '');
  }

  function check(field, ok) {
    field.setAttribute('aria-invalid', ok ? 'false' : 'true');
    return ok;
  }

  if (location.hash === '#bedankt') {
    setStatus('Bedankt, je bericht is binnen! Jayden neemt binnen 2 werkdagen contact met je op. Liever sneller? Bel of app 06 30743596.', 'ok');
    const sec = document.getElementById('contact');
    if (sec) sec.scrollIntoView();
  }

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = form.elements['naam'];
    const reach = form.elements['bereik'];
    const okName = check(name, name.value.trim().length > 1);
    const okReach = check(reach, reach.value.trim().length > 5);
    if (!okName || !okReach) {
      setStatus('Vul je naam en een telefoonnummer of e-mailadres in.', 'err');
      (okName ? reach : name).focus();
      return;
    }
    if (!cfg.formEndpoint) {
      setStatus('Het formulier is nog niet gekoppeld. Deze site is nog in opbouw.', 'err');
      return;
    }
    // Versie 8: versturen op de achtergrond (geen omweg via FormSubmit en geen Engelse captcha-pagina)
    if (form.querySelector('[name="_honey"]') && form.querySelector('[name="_honey"]').value) { setStatus('Bedankt!', 'ok'); return; }
    const zaak = form.elements['zaak'] ? form.elements['zaak'].value.trim() : '';
    const picked = Array.from(form.querySelectorAll('input[name="interesse"]')).filter((b) => b.checked).map((b) => b.value);
    const data = {
      Naam: name.value.trim(),
      Zaak: zaak,
      'Telefoon of e-mail': reach.value.trim(),
      Website: form.elements['website'] ? form.elements['website'].value.trim() : '',
      Interesse: picked.length ? picked.join(', ') : 'Niet aangegeven',
      Bericht: form.elements['bericht'] ? form.elements['bericht'].value.trim() : '',
      Pagina: location.pathname,
      access_key: cfg.formKey,
      subject: 'Nieuwe aanvraag via de Sovera-site' + (zaak ? ': ' + zaak : ''),
      from_name: 'Sovera-site'
    };
    if (/@/.test(data['Telefoon of e-mail'])) data.replyto = data['Telefoon of e-mail'];
    button.disabled = true;
    setStatus('Bezig met versturen...');
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 75000);
    const slow = setTimeout(() => setStatus('Nog even geduld, je bericht wordt verstuurd. Dit kan soms een halve minuut duren. Sluit de pagina niet.'), 5000);
    try {
      const res = await fetch(cfg.formEndpoint, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(data), signal: ctrl.signal });
      const out = await res.json().catch(() => ({}));
      if (!res.ok || String(out.success) !== 'true') throw new Error('mislukt');
      form.reset();
      setStatus('Bedankt, je bericht is binnen! Jayden neemt binnen 2 werkdagen contact met je op. Liever sneller? Bel of app 06 30743596.', 'ok');
    } catch (err) {
      // Lukt het niet? Dan niet laten hangen: meteen via WhatsApp met het bericht al ingevuld
      const txt = 'Hoi Sovera! Ik ben ' + data.Naam + (zaak ? ' van ' + zaak : '') + '. ' + (data.Bericht || 'Ik wil graag meer weten.') + ' Bereikbaar via: ' + data['Telefoon of e-mail'];
      status.className = 'form__status err';
      status.textContent = 'Versturen lukt nu even niet. ';
      const a = document.createElement('a');
      a.href = 'https://wa.me/' + (cfg.whatsapp || '31630743596') + '?text=' + encodeURIComponent(txt);
      a.target = '_blank'; a.rel = 'noopener';
      a.textContent = 'Stuur je bericht via WhatsApp';
      status.appendChild(a);
      status.appendChild(document.createTextNode(' of bel 06 30743596.'));
    } finally {
      clearTimeout(timer);
      clearTimeout(slow);
      button.disabled = false;
    }
  });
})();
