function img = bf_subband(comp, s, w, p)
%BF_SUBBAND  Phase steering per subband, coherent sum, one focus per range zone.
%   comp  compressed element data, from fls_compress
%   w     (elements x 1) element weights that sum to 1
%   p.subband_count      1 is a single-frequency beamformer
%   p.subband_zones      focus zones between the nearest and farthest range
r = s.range_m(:);  u = s.sin_bearing(:);
F = numel(comp.offsets);
bands = min(p.subband_count, F);
size_of = floor(F / bands) + ((1:bands) <= mod(F, bands));      % frequencies per subband
last = cumsum(size_of);
[zone, focus] = fls_zones(r, p.subband_zones);
img = complex(zeros(numel(r), numel(u)));
for k = unique(zone).'
    lag = fls_delays(s, repmat(focus(k), numel(u), 1), u) - 2 * focus(k) / s.c;    % beams x elements
    beams = complex(zeros(numel(u), F));
    for b = 1:bands
        i = last(b) - size_of(b) + 1:last(b);
        f = comp.f_ref + mean(comp.offsets(i));
        beams(:, i) = (exp(2i * pi * f * lag) .* w.') * comp.spec(:, i);
    end
    in = zone == k;
    img(in, :) = fls_sample_beams(beams, comp, s, r(in));
end
end
