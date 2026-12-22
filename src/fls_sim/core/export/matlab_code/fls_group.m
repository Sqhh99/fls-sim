function y = fls_group(x, most)
%FLS_GROUP  Average neighboring focused elements until at most MOST channels remain.
M = size(x, 2);
g = ceil(M / most);
y = complex(zeros(size(x, 1), ceil(M / g)));
for k = 1:size(y, 2)
    y(:, k) = mean(x(:, (k - 1) * g + 1:min(k * g, M)), 2);
end
end
