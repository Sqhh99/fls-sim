function fls_show(img, quantity, s, name, range_db)
%FLS_SHOW  Draw an image in meters around the sonar.
L = 20 * log10(max(abs(double(img)), 1e-12));
label = 'dB';
if strcmp(quantity, 'pressure')
    L = L - 10 * log10(2);                             % RMS level
    label = 'dB re 1 \muPa';
end
r = s.range_m(:);  u = s.sin_bearing(:).';
surface(r * u, r * sqrt(1 - u.^2), zeros(size(L)), L, 'EdgeColor', 'none');
axis equal tight;  view(2);
colormap(gca, gray(256));
top = max(L(:));
clim([top - range_db, top]);
c = colorbar;  c.Label.String = label;
xlabel('Starboard (m)');  ylabel('Forward (m)');
title(name, 'Interpreter', 'none');
if isfield(s, 'targets') && ~isempty(s.targets)        % true positions: [range_m, bearing_deg]
    hold on
    plot(s.targets(:, 1) .* sind(s.targets(:, 2)), s.targets(:, 1) .* cosd(s.targets(:, 2)), 'o', ...
        'Color', [0.9 0.3 0.1], 'MarkerSize', 10);
    hold off
end
end
