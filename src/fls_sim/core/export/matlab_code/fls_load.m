function d = fls_load(file)
%FLS_LOAD  Read ping.mat. Elements are sorted along the array axis.
%   d.volts (elements x samples), d.pos (elements x 3, array frame), d.tvg_db, d.fs
m = load(file);
if isfield(m, 'volts')
    v = double(m.volts);
elseif isfield(m, 'adc_code')
    v = double(m.adc_code) * double(m.volts_per_lsb);
else
    error('fls:data', '%s holds no passband samples. Export the ping with passband data.', file);
end
[~, order] = sort(m.element_positions_m(:, 2));
d.volts = v(order, :);
d.pos = m.element_positions_m(order, :);
d.tvg_db = double(m.tvg_db(:).');
d.fs = double(m.fs_hz);
end
