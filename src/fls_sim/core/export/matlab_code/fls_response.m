function G = fls_response(s, r, w)
%FLS_RESPONSE  G(k,l): value of beam k for a unit echo in the direction of beam l at range r.
%   Contains the exact spherical delays, the pulse spectrum and the element weights.
u = s.sin_bearing(:);
tau = fls_delays(s, repmat(r, numel(u), 1), u);        % beams x elements
B = abs(s.pulse.f_stop - s.pulse.f_start);
margin = 1;
if strcmp(s.pulse.kind, 'cw'), margin = 4; end
half = B / 2 + margin / s.pulse.duration;
spread = 2 * max(max(tau, [], 1) - min(tau, [], 1));
f = linspace(s.pulse.f0 - half, s.pulse.f0 + half, 24 + 2 * ceil(2 * half * spread));
q = abs(fls_pulse_spectrum(s.pulse, f)).^2 .* fls_range_window(s, f);
q = q / sum(q);
G = zeros(numel(u), numel(u));
for i = 1:numel(f)
    e = exp(2i * pi * f(i) * tau);
    G = G + (e .* (q(i) * w.')) * e';
end
G = (G + G') / 2;
end
