function [index, focus] = fls_zones(r, count)
%FLS_ZONES  Range zones that are even in 1/r: zone index of every range and focus range of every zone.
edges = 1 ./ linspace(1 / max(r(1), 1e-3), 1 / max(r(end), 1e-3), count + 1);
index = ones(numel(r), 1);
for k = 2:count
    index(r(:) >= edges(k)) = k;
end
focus = 2 ./ (1 ./ edges(1:end - 1) + 1 ./ edges(2:end));
end
