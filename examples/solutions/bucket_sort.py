def bucket_sort(A, n):
    B = []
    for i in range(n):
        B.append(create_bucket())

    for i in range(len(A)):
        index = int(n * (A[i] / 10))
        insert(A[i], B[index])

    for i in range(n):
        insertion_sort(B[i])

    return concatenate(B)


# Optional: your own insertion sort replaces the provided one.
def insertion_sort(bucket):
    for i in range(1, len(bucket)):
        j = i
        while j > 0 and compare(bucket[j - 1], bucket[j]) > 0:
            swap(bucket, j - 1, j)
            j -= 1
