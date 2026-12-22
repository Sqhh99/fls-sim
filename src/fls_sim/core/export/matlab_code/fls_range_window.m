function w = fls_range_window(s, f)
%FLS_RANGE_WINDOW  Extra spectral window of the matched filter.
w = ones(size(f));
if strcmp(s.range_window, 'hann') && ~strcmp(s.pulse.kind, 'cw')
    x = (f - s.pulse.f0) / abs(s.pulse.f_stop - s.pulse.f_start);
    w = (abs(x) <= 0.5) .* cos(pi * min(max(x, -0.5), 0.5)).^2;
end
end
