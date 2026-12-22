function img = fls_sample_beams(beams, comp, s, r)
%FLS_SAMPLE_BEAMS  Beam spectra (beams x frequencies) as image columns at the times 2*r/c.
[z, rate] = fls_oversample(beams, comp);
t = 2 * r(:) / s.c;
x = t * rate;
n = min(max(floor(x), 0), size(z, 1) - 2);
f = x - n;
img = (z(n + 1, :) .* (1 - f) + z(n + 2, :) .* f) .* (x < size(z, 1) - 1);
img = img .* exp(2i * pi * mod(comp.f_ref * (t + comp.half_pulse), 1));
end
